from .models import Cart


def cart_summary(request):
    """Expose active cart item count to templates for the navigation badge."""
    if not request.user.is_authenticated:
        return {'cart_item_count': 0}

    cart = (
        Cart.objects.filter(user=request.user, is_active=True)
        .prefetch_related('items')
        .first()
    )
    return {'cart_item_count': cart.total_items if cart else 0}
