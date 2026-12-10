from decimal import Decimal, InvalidOperation

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db.models import Count, F, Q
from django.db.models.functions import Coalesce
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from .forms import ReviewForm
from .models import Author, Book, Category, Review, Wishlist


def home(request):
    base_qs = Book.objects.select_related('author', 'category')
    featured_books = list(base_qs.filter(is_featured=True)[:8])
    trending_books = list(base_qs.filter(is_trending=True)[:8])
    latest_books = list(base_qs.order_by('-created_at')[:8])
    special_offers = list(
        base_qs.filter(
            Q(is_special_offer=True)
            | (Q(discount_price__isnull=False) & Q(discount_price__lt=F('regular_price')))
        ).distinct()[:6]
    )

    # Fallbacks so sections always look rich even with small datasets
    if not featured_books:
        featured_books = latest_books[:4]
    if not trending_books:
        trending_books = latest_books[:4]

    categories = Category.objects.annotate(book_count=Count('books')).order_by('-book_count', 'name')[:8]
    authors = Author.objects.annotate(book_count=Count('books')).order_by('-book_count', 'name')[:6]

    hero_book = featured_books[0] if featured_books else (latest_books[0] if latest_books else None)

    context = {
        'hero_book': hero_book,
        'featured_books': featured_books,
        'trending_books': trending_books,
        'latest_books': latest_books,
        'special_offers': special_offers,
        'categories': categories,
        'authors': authors,
    }
    return render(request, 'books/home.html', context)


def book_list(request):
    query = request.GET.get('q', '').strip()
    category_slug = request.GET.get('category', '').strip()
    author_slug = request.GET.get('author', '').strip()
    min_price_raw = request.GET.get('min_price', '').strip()
    max_price_raw = request.GET.get('max_price', '').strip()
    sort_by = request.GET.get('sort', 'newest').strip()
    offers_only = request.GET.get('offers', '').strip() == '1'

    books = Book.objects.select_related('author', 'category').annotate(
        selling_price=Coalesce('discount_price', 'regular_price')
    )

    if query:
        books = books.filter(
            Q(title__icontains=query)
            | Q(author__name__icontains=query)
            | Q(isbn__icontains=query)
            | Q(publisher__icontains=query)
            | Q(synopsis__icontains=query)
            | Q(category__name__icontains=query)
        )

    selected_category = None
    if category_slug:
        selected_category = Category.objects.filter(slug=category_slug).first()
        if selected_category:
            books = books.filter(category=selected_category)

    selected_author = None
    if author_slug:
        selected_author = Author.objects.filter(slug=author_slug).first()
        if selected_author:
            books = books.filter(author=selected_author)

    if offers_only:
        books = books.filter(
            Q(is_special_offer=True)
            | (Q(discount_price__isnull=False) & Q(discount_price__lt=F('regular_price')))
        )

    if min_price_raw:
        try:
            min_price = Decimal(min_price_raw)
            books = books.filter(selling_price__gte=min_price)
        except InvalidOperation:
            pass

    if max_price_raw:
        try:
            max_price = Decimal(max_price_raw)
            books = books.filter(selling_price__lte=max_price)
        except InvalidOperation:
            pass

    sort_map = {
        'newest': ('-created_at', 'title'),
        'price_asc': ('selling_price', 'title'),
        'price_desc': ('-selling_price', 'title'),
        'title': ('title',),
    }
    books = books.order_by(*sort_map.get(sort_by, ('-created_at', 'title')))

    paginator = Paginator(books, 12)
    page_number = request.GET.get('page')
    page_obj = paginator.get_page(page_number)

    categories = Category.objects.annotate(book_count=Count('books')).order_by('name')
    authors = Author.objects.annotate(book_count=Count('books')).order_by('name')

    wishlisted_ids = set()
    if request.user.is_authenticated:
        wishlisted_ids = set(
            Wishlist.objects.filter(user=request.user).values_list('book_id', flat=True)
        )

    context = {
        'books': page_obj,
        'page_obj': page_obj,
        'total_results': paginator.count,
        'query': query,
        'selected_category': selected_category,
        'selected_author': selected_author,
        'category_slug': category_slug,
        'author_slug': author_slug,
        'min_price': min_price_raw,
        'max_price': max_price_raw,
        'sort_by': sort_by,
        'offers_only': offers_only,
        'categories': categories,
        'authors': authors,
        'wishlisted_ids': wishlisted_ids,
    }
    return render(request, 'books/book_list.html', context)


def book_detail(request, slug: str):
    book = get_object_or_404(
        Book.objects.select_related('author', 'category').prefetch_related('images', 'reviews__user'),
        slug=slug,
    )
    related_books = (
        Book.objects.select_related('author', 'category')
        .filter(Q(category=book.category) | Q(author=book.author))
        .exclude(pk=book.pk)
        .distinct()[:4]
    )

    in_wishlist = False
    user_review = None
    if request.user.is_authenticated:
        in_wishlist = Wishlist.objects.filter(user=request.user, book=book).exists()
        user_review = Review.objects.filter(user=request.user, book=book).first()

    review_form = ReviewForm(instance=user_review)

    context = {
        'book': book,
        'gallery_images': list(book.images.all()),
        'related_books': related_books,
        'in_wishlist': in_wishlist,
        'reviews': book.reviews.select_related('user').all(),
        'user_review': user_review,
        'review_form': review_form,
    }
    return render(request, 'books/book_detail.html', context)


@login_required
@require_POST
def add_review(request, slug: str):
    book = get_object_or_404(Book, slug=slug)
    existing = Review.objects.filter(user=request.user, book=book).first()
    form = ReviewForm(request.POST, instance=existing)
    if form.is_valid():
        review = form.save(commit=False)
        review.user = request.user
        review.book = book
        review.save()
        messages.success(request, 'Thank you! Your book review has been saved.')
    else:
        messages.error(request, 'Please select a valid rating between 1 and 5.')
    return redirect('books:book_detail', slug=book.slug)


@login_required
def wishlist_view(request):
    items = (
        Wishlist.objects.filter(user=request.user)
        .select_related('book__author', 'book__category')
    )
    return render(request, 'books/wishlist.html', {'wishlist_items': items})


@login_required
@require_POST
def toggle_wishlist(request, book_id: int):
    book = get_object_or_404(Book, pk=book_id)
    entry, created = Wishlist.objects.get_or_create(user=request.user, book=book)
    if created:
        messages.success(request, f'"{book.title}" added to your wishlist.')
    else:
        entry.delete()
        messages.info(request, f'"{book.title}" removed from your wishlist.')

    next_url = request.POST.get('next')
    if next_url and next_url.startswith('/'):
        return redirect(next_url)
    return redirect('books:book_detail', slug=book.slug)
