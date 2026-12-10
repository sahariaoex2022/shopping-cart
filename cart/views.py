from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from books.models import Book

from .models import Cart, CartItem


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


@login_required
def cart_detail(request):
    cart = Cart.get_or_create_active(request.user)
    items = list(cart.items.select_related('book'))
    context = {
        'cart': cart,
        'items': items,
        'cart_total': cart.total_price,
        'total_items': cart.total_items,
        'has_stock_issues': any(item.exceeds_stock for item in items),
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
                f'Added "{book.title}" (x{item.quantity}) to your cart.',
            )
        else:
            messages.success(
                request,
                f'Updated "{book.title}" quantity to {item.quantity} in your cart.',
            )

    return _safe_redirect_target(request, default_url='cart:cart_detail')


@login_required
@require_POST
def update_item(request, item_id: int):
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
        messages.success(
            request,
            f'Updated quantity of "{item.book.title}" to {item.quantity}.',
        )

    return redirect('cart:cart_detail')


@login_required
@require_POST
def remove_item(request, item_id: int):
    cart = Cart.get_or_create_active(request.user)
    item = get_object_or_404(
        CartItem.objects.select_related('book'),
        pk=item_id,
        cart=cart,
    )
    book_title = item.book.title
    item.delete()
    messages.success(request, f'Removed "{book_title}" from your cart.')
    return redirect('cart:cart_detail')


@login_required
@require_POST
def clear_cart(request):
    cart = Cart.get_or_create_active(request.user)
    deleted_count, _ = cart.items.all().delete()
    if deleted_count:
        messages.success(request, 'Cleared all items from your cart.')
    else:
        messages.info(request, 'Your cart is already empty.')
    return redirect('cart:cart_detail')
