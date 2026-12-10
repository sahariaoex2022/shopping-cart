from decimal import Decimal

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from books.models import Book
from orders.models import Coupon

from .models import Cart, CartItem

FREE_SHIPPING_THRESHOLD = Decimal(str(getattr(settings, 'FREE_SHIPPING_THRESHOLD', 1500)))
STANDARD_SHIPPING_FEE = Decimal(str(getattr(settings, 'DELIVERY_CHARGE_INSIDE_DHAKA', 60)))


def _parse_quantity(raw_value: str) -> int:
    try:
        return int(raw_value)
    except (TypeError, ValueError) as exc:
        raise ValidationError('Quantity must be a valid whole number.') from exc


def _safe_redirect_target(request, default_url: str = 'cart:cart_detail'):
    next_url = request.POST.get('next')
    if next_url and url_has_allowed_host_and_scheme(
        url=next_url,
        allowed_hosts={request.get_host()},
        require_https=request.is_secure(),
    ):
        return redirect(next_url)
    return redirect(default_url)


def _get_session_coupon(request, subtotal: Decimal):
    code = request.session.get('applied_coupon_code')
    if not code:
        return None, Decimal('0.00')
    coupon = Coupon.objects.filter(code__iexact=code).first()
    if not coupon or not coupon.is_valid_for_amount(subtotal):
        request.session.pop('applied_coupon_code', None)
        return None, Decimal('0.00')
    return coupon, coupon.calculate_discount(subtotal)


@login_required
def cart_detail(request):
    cart = Cart.get_or_create_active(request.user)
    items = list(cart.items.select_related('book__author', 'book__category'))
    cart_total = cart.total_price
    coupon, coupon_discount = _get_session_coupon(request, cart_total)
    discounted_subtotal = max(Decimal('0.00'), cart_total - coupon_discount)

    qualifies_free_shipping = bool(items) and discounted_subtotal >= FREE_SHIPPING_THRESHOLD
    shipping_cost = (
        Decimal('0.00')
        if (not items or qualifies_free_shipping)
        else STANDARD_SHIPPING_FEE
    )
    remaining_for_free_shipping = max(
        Decimal('0.00'),
        FREE_SHIPPING_THRESHOLD - discounted_subtotal,
    )
    grand_total = discounted_subtotal + shipping_cost

    context = {
        'cart': cart,
        'items': items,
        'cart_total': cart_total,
        'coupon': coupon,
        'coupon_discount': coupon_discount,
        'total_savings': cart.total_savings + coupon_discount,
        'total_items': cart.total_items,
        'unique_book_count': len(items),
        'has_stock_issues': any(item.exceeds_stock for item in items),
        'standard_shipping_fee': STANDARD_SHIPPING_FEE,
        'free_shipping_threshold': FREE_SHIPPING_THRESHOLD,
        'qualifies_free_shipping': qualifies_free_shipping,
        'shipping_cost': shipping_cost,
        'remaining_for_free_shipping': remaining_for_free_shipping,
        'order_total': grand_total,
        'grand_total': grand_total,
    }
    return render(request, 'cart/cart_detail.html', context)


@login_required
@require_POST
def add_to_cart(request, book_id: int):
    book = get_object_or_404(Book, pk=book_id)
    cart = Cart.get_or_create_active(request.user)

    try:
        quantity = _parse_quantity(request.POST.get('quantity', '1'))
        item, created = cart.add_book(book, quantity=quantity)
    except ValidationError as exc:
        messages.error(request, ' '.join(exc.messages))
    else:
        if created:
            messages.success(
                request,
                f'"{book.title}" added to your cart (qty: {item.quantity}).',
            )
        else:
            messages.success(
                request,
                f'Updated "{book.title}" quantity in cart to {item.quantity}.',
            )

    return _safe_redirect_target(request, default_url='cart:cart_detail')


@login_required
@require_POST
def buy_now(request, book_id: int):
    book = get_object_or_404(Book, pk=book_id)
    cart = Cart.get_or_create_active(request.user)

    try:
        quantity = _parse_quantity(request.POST.get('quantity', '1'))
        cart.add_book(book, quantity=quantity)
    except ValidationError as exc:
        messages.error(request, ' '.join(exc.messages))
        return redirect('books:book_detail', slug=book.slug)

    return redirect('orders:checkout')


@login_required
@require_POST
def update_cart_item(request, item_id: int):
    cart = Cart.get_or_create_active(request.user)
    item = get_object_or_404(
        CartItem.objects.select_related('book'),
        pk=item_id,
        cart=cart,
    )

    try:
        quantity = _parse_quantity(request.POST.get('quantity'))
        cart.update_item_quantity(item, quantity)
    except ValidationError as exc:
        messages.error(request, ' '.join(exc.messages))
    else:
        messages.success(request, 'Cart updated successfully!')

    return redirect('cart:cart_detail')


@login_required
@require_POST
def remove_cart_item(request, item_id: int):
    cart = Cart.get_or_create_active(request.user)
    item = get_object_or_404(
        CartItem.objects.select_related('book'),
        pk=item_id,
        cart=cart,
    )
    book_title = item.book.title
    item.delete()
    messages.success(request, f'"{book_title}" removed from your cart.')
    return redirect('cart:cart_detail')


@login_required
@require_POST
def clear_cart(request):
    cart = Cart.get_or_create_active(request.user)
    deleted_count, _ = cart.items.all().delete()
    request.session.pop('applied_coupon_code', None)
    if deleted_count:
        messages.success(request, 'Cleared all items from your cart.')
    else:
        messages.info(request, 'Your cart is already empty.')
    return redirect('cart:cart_detail')


@login_required
@require_POST
def apply_coupon(request):
    code = request.POST.get('code', '').strip().upper()
    cart = Cart.get_or_create_active(request.user)
    subtotal = cart.total_price

    if not code:
        messages.error(request, 'Please enter a coupon code.')
        return redirect('cart:cart_detail')

    coupon = Coupon.objects.filter(code__iexact=code).first()
    if not coupon or not coupon.is_valid_for_amount(subtotal):
        messages.error(request, f'Coupon "{code}" is invalid, expired, or does not meet minimum order requirements.')
        return redirect('cart:cart_detail')

    request.session['applied_coupon_code'] = coupon.code
    messages.success(request, f'Coupon "{coupon.code}" applied! You save ৳ {coupon.calculate_discount(subtotal):.2f}.')
    return redirect('cart:cart_detail')


@login_required
@require_POST
def remove_coupon(request):
    request.session.pop('applied_coupon_code', None)
    messages.info(request, 'Coupon removed.')
    return redirect('cart:cart_detail')


# Backwards-compatible aliases
update_item = update_cart_item
remove_item = remove_cart_item
