from .models import Category, Wishlist


def catalog_navigation(request):
    """Provide top categories and wishlist count across all customer templates."""
    nav_categories = Category.objects.all()[:8]
    wishlist_count = 0
    if request.user.is_authenticated:
        wishlist_count = Wishlist.objects.filter(user=request.user).count()
    return {
        'nav_categories': nav_categories,
        'wishlist_count': wishlist_count,
    }
