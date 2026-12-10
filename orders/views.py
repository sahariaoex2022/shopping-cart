from decimal import Decimal

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.core.mail import send_mail
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from accounts.models import Address, Profile
from cart.models import Cart
from payments.models import Payment

from .forms import CheckoutForm
from .models import Coupon, Order, OrderItem


def send_order_confirmation_email(order: Order) -> None:
    subject = f'BookNest Order Confirmation — {order.order_number}'
    lines = [
        f'Hello {order.customer_name},',
        '',
        f'Thank you for ordering from BookNest! Your order {order.order_number} has been placed.',
        f'Payment Method: {order.get_payment_method_display()}',
        f'Payment Status: {order.get_payment_status_display()}',
        f'Order Status: {order.get_status_display()}',
        '',
        'Order Items:',
    ]
    for item in order.items.all():
        lines.append(f' - {item.book_title} x {item.quantity} = BDT {item.subtotal:.2f}')
    lines.extend([
        '',
        f'Subtotal: BDT {order.subtotal:.2f}',
        f'Discount: BDT {order.discount_amount:.2f}',
        f'Delivery Charge: BDT {order.delivery_charge:.2f}',
        f'Total Amount: BDT {order.total_amount:.2f}',
        '',
        f'Shipping Address: {order.shipping_address}, {order.district}',
        '',
        'Happy Reading,',
        'BookNest Team',
    ])
    try:
        send_mail(
            subject,
            '\n'.join(lines),
            settings.DEFAULT_FROM_EMAIL,
            [order.email],
            fail_silently=True,
        )
    except Exception:
        pass


@login_required
def checkout(request):
    cart = Cart.get_or_create_active(request.user)
    items = list(cart.items.select_related('book__author'))

    if not items:
        messages.warning(request, 'Your cart is empty. Add some books before checking out.')
        return redirect('books:book_list')

    if any(item.exceeds_stock for item in items):
        messages.error(
            request,
            'Some items in your cart exceed available stock. Please adjust quantities before checkout.',
        )
        return redirect('cart:cart_detail')

    subtotal = cart.total_price
    coupon_code = request.session.get('applied_coupon_code')
    coupon = Coupon.objects.filter(code__iexact=coupon_code).first() if coupon_code else None
    if coupon and not coupon.is_valid_for_amount(subtotal):
        coupon = None
        request.session.pop('applied_coupon_code', None)
    discount_amount = coupon.calculate_discount(subtotal) if coupon else Decimal('0.00')
    net_subtotal = max(Decimal('0.00'), subtotal - discount_amount)

    saved_addresses = list(request.user.addresses.all())
    default_address = next((a for a in saved_addresses if a.is_default), saved_addresses[0] if saved_addresses else None)
    profile_obj, _ = Profile.objects.get_or_create(user=request.user)

    if request.method == 'POST':
        form = CheckoutForm(request.POST)
        if form.is_valid():
            cd = form.cleaned_data
            delivery_charge = Order.calculate_delivery_charge(cd['district'], net_subtotal)
            total_amount = net_subtotal + delivery_charge

            try:
                with transaction.atomic():
                    # Re-verify current book prices & stock on server side
                    for cart_item in items:
                        cart_item.book.refresh_from_db()
                        if cart_item.quantity > cart_item.book.stock:
                            raise ValidationError(
                                f'Only {cart_item.book.stock} copy/copies of "{cart_item.book.title}" available.'
                            )

                    order = Order.objects.create(
                        user=request.user,
                        customer_name=cd['customer_name'],
                        email=cd['email'],
                        phone=cd['phone'],
                        shipping_address=cd['shipping_address'],
                        district=cd['district'],
                        order_notes=cd.get('order_notes', ''),
                        coupon=coupon,
                        subtotal=subtotal,
                        discount_amount=discount_amount,
                        delivery_charge=delivery_charge,
                        total_amount=total_amount,
                        payment_method=cd['payment_method'],
                        payment_status=Order.PAYMENT_PENDING,
                        status=Order.STATUS_PENDING,
                    )

                    for cart_item in items:
                        OrderItem.objects.create(
                            order=order,
                            book=cart_item.book,
                            book_title=cart_item.book.title,
                            book_author=cart_item.book.author.name,
                            unit_price=cart_item.unit_price,
                            quantity=cart_item.quantity,
                            subtotal=cart_item.subtotal,
                        )

                    if cd.get('save_address'):
                        Address.objects.update_or_create(
                            user=request.user,
                            label='Checkout Address',
                            defaults={
                                'full_name': cd['customer_name'],
                                'email': cd['email'],
                                'phone': cd['phone'],
                                'address_line': cd['shipping_address'],
                                'district': cd['district'],
                                'is_default': not saved_addresses,
                            },
                        )

                    if cd['payment_method'] == Order.PAYMENT_METHOD_COD:
                        order.deduct_stock()
                        Payment.objects.create(
                            order=order,
                            gateway=Payment.GATEWAY_COD,
                            amount=order.total_amount,
                            currency='BDT',
                            status=Payment.STATUS_INITIATED,
                        )
                        cart.items.all().delete()
                        request.session.pop('applied_coupon_code', None)
            except ValidationError as exc:
                messages.error(request, ' '.join(exc.messages))
                return redirect('cart:cart_detail')

            if order.payment_method == Order.PAYMENT_METHOD_SSLCOMMERZ:
                return redirect('payments:initiate', order_number=order.order_number)

            send_order_confirmation_email(order)
            messages.success(
                request,
                f'Order {order.order_number} placed successfully with Cash on Delivery!',
            )
            return redirect('orders:order_detail', order_number=order.order_number)
    else:
        initial = {
            'customer_name': (
                default_address.full_name
                if default_address
                else (request.user.get_full_name() or request.user.username)
            ),
            'email': (default_address.email if default_address and default_address.email else request.user.email),
            'phone': (default_address.phone if default_address else profile_obj.phone),
            'district': default_address.district if default_address else 'Dhaka',
            'shipping_address': default_address.address_line if default_address else '',
            'payment_method': Order.PAYMENT_METHOD_SSLCOMMERZ,
        }
        form = CheckoutForm(initial=initial)

    selected_district = form.data.get('district') if request.method == 'POST' else form.initial.get('district', 'Dhaka')
    delivery_charge = Order.calculate_delivery_charge(selected_district, net_subtotal)
    grand_total = net_subtotal + delivery_charge

    context = {
        'form': form,
        'items': items,
        'subtotal': subtotal,
        'coupon': coupon,
        'discount_amount': discount_amount,
        'net_subtotal': net_subtotal,
        'delivery_charge': delivery_charge,
        'grand_total': grand_total,
        'saved_addresses': saved_addresses,
        'inside_dhaka_fee': getattr(settings, 'DELIVERY_CHARGE_INSIDE_DHAKA', 60),
        'outside_dhaka_fee': getattr(settings, 'DELIVERY_CHARGE_OUTSIDE_DHAKA', 120),
        'free_shipping_threshold': getattr(settings, 'FREE_SHIPPING_THRESHOLD', 1500),
    }
    return render(request, 'orders/checkout.html', context)


@login_required
def my_orders(request):
    status_filter = request.GET.get('status', '').strip().upper()
    orders = Order.objects.filter(user=request.user).prefetch_related('items', 'payments')
    if status_filter and status_filter in dict(Order.STATUS_CHOICES):
        orders = orders.filter(status=status_filter)

    return render(
        request,
        'orders/my_orders.html',
        {
            'orders': orders,
            'status_filter': status_filter,
            'status_choices': Order.STATUS_CHOICES,
        },
    )


@login_required
def order_detail(request, order_number: str):
    order = get_object_or_404(
        Order.objects.prefetch_related('items__book', 'payments'),
        order_number=order_number,
        user=request.user,
    )
    return render(
        request,
        'orders/order_detail.html',
        {
            'order': order,
            'latest_payment': order.latest_payment,
        },
    )


@login_required
@require_POST
def cancel_order(request, order_number: str):
    order = get_object_or_404(Order, order_number=order_number, user=request.user)
    if not order.can_cancel:
        messages.error(
            request,
            f'Order {order.order_number} cannot be cancelled because its status is "{order.get_status_display()}".',
        )
        return redirect('orders:order_detail', order_number=order.order_number)

    with transaction.atomic():
        order.restore_stock()
        order.status = Order.STATUS_CANCELLED
        if order.payment_status == Order.PAYMENT_PENDING:
            order.payment_status = Order.PAYMENT_CANCELLED
        order.save(update_fields=['status', 'payment_status', 'updated_at'])

    messages.success(request, f'Order {order.order_number} has been cancelled.')
    return redirect('orders:order_detail', order_number=order.order_number)


@login_required
def order_invoice(request, order_number: str):
    qs = Order.objects.prefetch_related('items', 'payments')
    if request.user.is_staff:
        order = get_object_or_404(qs, order_number=order_number)
    else:
        order = get_object_or_404(qs, order_number=order_number, user=request.user)
    return render(request, 'orders/invoice.html', {'order': order})
