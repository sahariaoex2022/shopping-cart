from decimal import Decimal, InvalidOperation

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.db import transaction
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.csrf import csrf_exempt

from cart.models import Cart
from orders.models import Order
from orders.views import send_order_confirmation_email

from .models import Payment
from .sslcommerz import (
    SSLCommerzClient,
    SSLCommerzError,
    generate_sandbox_demo_val_id,
    verify_sandbox_demo_val_id,
)


def _validate_and_finalize_payment(payment: Payment, val_id: str, callback_payload: dict) -> tuple[bool, str]:
    """
    Validate an SSLCommerz transaction strictly on the server side before
    marking any order as PAID.
    """
    if payment.status == Payment.STATUS_VALIDATED and payment.order.payment_status == Order.PAYMENT_PAID:
        return True, 'Payment was already validated.'

    client = SSLCommerzClient()
    is_demo_mode = (
        not client.is_configured
        and settings.DEBUG
        and callback_payload.get('sandbox_demo') == '1'
    )

    try:
        if is_demo_mode:
            validation_data = verify_sandbox_demo_val_id(val_id, payment.transaction_id, payment.amount)
        else:
            validation_data = client.validate_transaction(val_id)
    except SSLCommerzError as exc:
        payment.status = Payment.STATUS_FAILED
        payment.raw_response = {
            'callback': callback_payload,
            'validation_error': str(exc),
        }
        payment.save(update_fields=['status', 'raw_response', 'updated_at'])
        return False, str(exc)

    api_status = str(validation_data.get('status', '')).upper()
    returned_tran_id = str(validation_data.get('tran_id', ''))
    returned_currency = str(validation_data.get('currency', 'BDT')).upper()
    try:
        returned_amount = Decimal(str(validation_data.get('amount', '0')))
    except InvalidOperation:
        returned_amount = Decimal('-1')

    if (
        api_status not in ('VALID', 'VALIDATED')
        or returned_tran_id != payment.transaction_id
        or returned_amount != payment.amount
        or returned_currency != payment.currency
    ):
        payment.status = Payment.STATUS_FAILED
        payment.raw_response = {
            'callback': callback_payload,
            'validation': validation_data,
        }
        payment.save(update_fields=['status', 'raw_response', 'updated_at'])
        return False, 'Transaction validation failed: amount, transaction ID, or status mismatch.'

    try:
        with transaction.atomic():
            order = Order.objects.select_for_update().get(pk=payment.order_id)
            order.deduct_stock()

            payment.val_id = str(validation_data.get('val_id') or val_id)
            payment.bank_tran_id = str(validation_data.get('bank_tran_id', ''))
            payment.card_type = str(
                validation_data.get('card_type') or callback_payload.get('card_type', '')
            )
            payment.status = Payment.STATUS_VALIDATED
            payment.raw_response = {
                'callback': callback_payload,
                'validation': validation_data,
            }
            payment.save()

            order.payment_status = Order.PAYMENT_PAID
            order.status = Order.STATUS_CONFIRMED
            order.save(update_fields=['payment_status', 'status', 'updated_at'])

            active_cart = Cart.objects.filter(user=order.user, is_active=True).first()
            if active_cart:
                active_cart.items.all().delete()
    except ValidationError as exc:
        payment.status = Payment.STATUS_FAILED
        payment.raw_response = {'validation': validation_data, 'stock_error': exc.messages}
        payment.save(update_fields=['status', 'raw_response', 'updated_at'])
        return False, ' '.join(exc.messages)

    send_order_confirmation_email(payment.order)
    return True, 'Payment validated and order confirmed!'


@login_required
def initiate_payment(request, order_number: str):
    order = get_object_or_404(Order, order_number=order_number, user=request.user)

    if order.payment_status == Order.PAYMENT_PAID:
        messages.info(request, f'Order {order.order_number} is already paid.')
        return redirect('orders:order_detail', order_number=order.order_number)

    if order.status == Order.STATUS_CANCELLED:
        messages.error(request, 'Cannot initiate payment for a cancelled order.')
        return redirect('orders:order_detail', order_number=order.order_number)

    payment = Payment.objects.create(
        order=order,
        gateway=Payment.GATEWAY_SSLCOMMERZ,
        amount=order.total_amount,
        currency='BDT',
        status=Payment.STATUS_INITIATED,
    )

    client = SSLCommerzClient()
    success_url = request.build_absolute_uri(reverse('payments:sslcommerz_success'))
    fail_url = request.build_absolute_uri(reverse('payments:sslcommerz_fail'))
    cancel_url = request.build_absolute_uri(reverse('payments:sslcommerz_cancel'))
    ipn_url = request.build_absolute_uri(reverse('payments:sslcommerz_ipn'))

    if not client.is_configured:
        if settings.DEBUG:
            return redirect('payments:sandbox_demo', tran_id=payment.transaction_id)
        messages.error(
            request,
            'SSLCommerz credentials are not configured on this server. Please choose Cash on Delivery or configure SSLCOMMERZ_STORE_ID and SSLCOMMERZ_STORE_PASSWD.',
        )
        return redirect('orders:order_detail', order_number=order.order_number)

    try:
        response_data = client.initiate_session(
            order=order,
            payment=payment,
            success_url=success_url,
            fail_url=fail_url,
            cancel_url=cancel_url,
            ipn_url=ipn_url,
        )
    except SSLCommerzError as exc:
        payment.status = Payment.STATUS_FAILED
        payment.raw_response = {'init_error': str(exc)}
        payment.save(update_fields=['status', 'raw_response', 'updated_at'])
        messages.error(request, f'SSLCommerz payment could not start: {exc}')
        return redirect('orders:order_detail', order_number=order.order_number)

    payment.raw_response = {'init_response': response_data}
    payment.save(update_fields=['raw_response', 'updated_at'])
    return redirect(response_data['GatewayPageURL'])


@login_required
def sandbox_demo(request, tran_id: str):
    """
    Local DEBUG-only interactive SSLCommerz Sandbox Simulator shown when
    SSLCOMMERZ_STORE_ID / SSLCOMMERZ_STORE_PASSWD are not set in .env.
    """
    if not settings.DEBUG:
        return HttpResponse('Sandbox simulator is only available in DEBUG mode.', status=403)

    payment = get_object_or_404(
        Payment.objects.select_related('order'),
        transaction_id=tran_id,
        order__user=request.user,
    )
    demo_val_id = generate_sandbox_demo_val_id(payment.transaction_id, payment.amount)
    return render(
        request,
        'payments/sandbox_demo.html',
        {
            'payment': payment,
            'order': payment.order,
            'demo_val_id': demo_val_id,
        },
    )


@csrf_exempt
def payment_success(request):
    payload = request.POST.dict() if request.method == 'POST' else request.GET.dict()
    tran_id = payload.get('tran_id', '').strip()
    val_id = payload.get('val_id', '').strip()

    if not tran_id:
        messages.error(request, 'Invalid payment callback: missing transaction ID.')
        return redirect('orders:my_orders')

    payment = Payment.objects.select_related('order').filter(transaction_id=tran_id).first()
    if not payment:
        messages.error(request, f'Transaction {tran_id} not found.')
        return redirect('orders:my_orders')

    ok, detail = _validate_and_finalize_payment(payment, val_id, payload)
    if ok:
        request.session.pop('applied_coupon_code', None)
        messages.success(
            request,
            f'Payment verified via SSLCommerz! Order {payment.order.order_number} is now Confirmed.',
        )
    else:
        messages.error(request, f'Payment verification failed: {detail}')

    if request.user.is_authenticated and request.user.pk == payment.order.user_id:
        return redirect('orders:order_detail', order_number=payment.order.order_number)
    return render(
        request,
        'payments/payment_result.html',
        {'payment': payment, 'order': payment.order, 'success': ok, 'message': detail},
    )


@csrf_exempt
def payment_fail(request):
    payload = request.POST.dict() if request.method == 'POST' else request.GET.dict()
    tran_id = payload.get('tran_id', '').strip()
    payment = Payment.objects.select_related('order').filter(transaction_id=tran_id).first()

    if payment and payment.status != Payment.STATUS_VALIDATED:
        payment.status = Payment.STATUS_FAILED
        payment.raw_response = {'fail_callback': payload}
        payment.save(update_fields=['status', 'raw_response', 'updated_at'])

        order = payment.order
        if order.payment_status != Order.PAYMENT_PAID:
            order.payment_status = Order.PAYMENT_FAILED
            order.save(update_fields=['payment_status', 'updated_at'])

    messages.error(request, 'Payment failed. You can retry payment from your order page.')
    if payment and request.user.is_authenticated and request.user.pk == payment.order.user_id:
        return redirect('orders:order_detail', order_number=payment.order.order_number)
    return render(
        request,
        'payments/payment_result.html',
        {
            'payment': payment,
            'order': payment.order if payment else None,
            'success': False,
            'message': 'Your payment failed or was declined by the gateway.',
        },
    )


@csrf_exempt
def payment_cancel(request):
    payload = request.POST.dict() if request.method == 'POST' else request.GET.dict()
    tran_id = payload.get('tran_id', '').strip()
    payment = Payment.objects.select_related('order').filter(transaction_id=tran_id).first()

    if payment and payment.status != Payment.STATUS_VALIDATED:
        payment.status = Payment.STATUS_CANCELLED
        payment.raw_response = {'cancel_callback': payload}
        payment.save(update_fields=['status', 'raw_response', 'updated_at'])

        order = payment.order
        if order.payment_status != Order.PAYMENT_PAID:
            order.payment_status = Order.PAYMENT_CANCELLED
            order.save(update_fields=['payment_status', 'updated_at'])

    messages.warning(request, 'Payment was cancelled. You can retry payment anytime from your order details.')
    if payment and request.user.is_authenticated and request.user.pk == payment.order.user_id:
        return redirect('orders:order_detail', order_number=payment.order.order_number)
    return render(
        request,
        'payments/payment_result.html',
        {
            'payment': payment,
            'order': payment.order if payment else None,
            'success': False,
            'message': 'Payment was cancelled before completion.',
        },
    )


@csrf_exempt
def payment_ipn(request):
    """Server-to-server Instant Payment Notification handler from SSLCommerz."""
    if request.method != 'POST':
        return HttpResponse('Method not allowed', status=405)

    payload = request.POST.dict()
    tran_id = payload.get('tran_id', '').strip()
    val_id = payload.get('val_id', '').strip()
    payment = Payment.objects.select_related('order').filter(transaction_id=tran_id).first()
    if not payment:
        return HttpResponse('Transaction not found', status=404)

    ok, detail = _validate_and_finalize_payment(payment, val_id, payload)
    return HttpResponse(detail, status=200 if ok else 400)
