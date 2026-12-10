from decimal import Decimal
from functools import wraps

from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.db.models import Count, Q, Sum
from django.http import HttpResponseForbidden
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from books.models import Author, Book, BookImage, Category
from orders.models import Coupon, Order

from .forms import AuthorForm, BookForm, CategoryForm, CouponForm, OrderStatusForm

User = get_user_model()


def staff_required(view_func):
    @login_required
    @wraps(view_func)
    def _wrapped(request, *args, **kwargs):
        if not request.user.is_staff:
            return HttpResponseForbidden('Admin staff access is required to view the dashboard.')
        return view_func(request, *args, **kwargs)

    return _wrapped


@staff_required
def dashboard_home(request):
    total_books = Book.objects.count()
    total_orders = Order.objects.count()
    total_customers = User.objects.filter(is_staff=False).count()
    sales_agg = (
        Order.objects.exclude(status=Order.STATUS_CANCELLED)
        .filter(Q(payment_status=Order.PAYMENT_PAID) | Q(status=Order.STATUS_DELIVERED))
        .aggregate(total=Sum('total_amount'))
    )
    total_sales = sales_agg['total'] or Decimal('0.00')
    pending_orders_count = Order.objects.filter(status=Order.STATUS_PENDING).count()

    recent_orders = Order.objects.select_related('user').prefetch_related('payments')[:8]
    low_stock_books = Book.objects.select_related('author', 'category').filter(stock__lte=5).order_by('stock', 'title')[:8]

    status_counts = {
        row['status']: row['count']
        for row in Order.objects.values('status').annotate(count=Count('id'))
    }
    status_summary = [
        (code, label, status_counts.get(code, 0))
        for code, label in Order.STATUS_CHOICES
    ]

    context = {
        'total_books': total_books,
        'total_orders': total_orders,
        'total_customers': total_customers,
        'total_sales': total_sales,
        'pending_orders_count': pending_orders_count,
        'recent_orders': recent_orders,
        'low_stock_books': low_stock_books,
        'status_summary': status_summary,
    }
    return render(request, 'dashboard/index.html', context)


# ---------- Category Management ----------

@staff_required
def category_list(request):
    categories = Category.objects.annotate(book_count=Count('books')).order_by('name')
    return render(request, 'dashboard/category_list.html', {'categories': categories})


@staff_required
def category_create(request):
    if request.method == 'POST':
        form = CategoryForm(request.POST)
        if form.is_valid():
            form.save()
            messages.success(request, 'Category created successfully.')
            return redirect('dashboard:category_list')
    else:
        form = CategoryForm()
    return render(request, 'dashboard/category_form.html', {'form': form, 'is_edit': False})


@staff_required
def category_edit(request, pk: int):
    category = get_object_or_404(Category, pk=pk)
    if request.method == 'POST':
        form = CategoryForm(request.POST, instance=category)
        if form.is_valid():
            form.save()
            messages.success(request, f'Category "{category.name}" updated.')
            return redirect('dashboard:category_list')
    else:
        form = CategoryForm(instance=category)
    return render(request, 'dashboard/category_form.html', {'form': form, 'category': category, 'is_edit': True})


@staff_required
@require_POST
def category_delete(request, pk: int):
    category = get_object_or_404(Category, pk=pk)
    name = category.name
    category.delete()
    messages.success(request, f'Category "{name}" deleted.')
    return redirect('dashboard:category_list')


# ---------- Author Management ----------

@staff_required
def author_list(request):
    authors = Author.objects.annotate(book_count=Count('books')).order_by('name')
    return render(request, 'dashboard/author_list.html', {'authors': authors})


@staff_required
def author_create(request):
    if request.method == 'POST':
        form = AuthorForm(request.POST, request.FILES)
        if form.is_valid():
            form.save()
            messages.success(request, 'Author created successfully.')
            return redirect('dashboard:author_list')
    else:
        form = AuthorForm()
    return render(request, 'dashboard/author_form.html', {'form': form, 'is_edit': False})


@staff_required
def author_edit(request, pk: int):
    author = get_object_or_404(Author, pk=pk)
    if request.method == 'POST':
        form = AuthorForm(request.POST, request.FILES, instance=author)
        if form.is_valid():
            form.save()
            messages.success(request, f'Author "{author.name}" updated.')
            return redirect('dashboard:author_list')
    else:
        form = AuthorForm(instance=author)
    return render(request, 'dashboard/author_form.html', {'form': form, 'author': author, 'is_edit': True})


@staff_required
@require_POST
def author_delete(request, pk: int):
    author = get_object_or_404(Author, pk=pk)
    name = author.name
    author.delete()
    messages.success(request, f'Author "{name}" deleted.')
    return redirect('dashboard:author_list')


# ---------- Book Management ----------

@staff_required
def book_list(request):
    q = request.GET.get('q', '').strip()
    stock_filter = request.GET.get('stock', '').strip()
    books = Book.objects.select_related('author', 'category').order_by('-created_at')
    if q:
        books = books.filter(
            Q(title__icontains=q) | Q(author__name__icontains=q) | Q(isbn__icontains=q)
        )
    if stock_filter == 'low':
        books = books.filter(stock__gt=0, stock__lte=5)
    elif stock_filter == 'out':
        books = books.filter(stock=0)

    return render(
        request,
        'dashboard/book_list.html',
        {'books': books, 'q': q, 'stock_filter': stock_filter},
    )


@staff_required
def book_create(request):
    if request.method == 'POST':
        form = BookForm(request.POST, request.FILES)
        if form.is_valid():
            book = form.save()
            for idx, uploaded in enumerate(request.FILES.getlist('gallery_images')):
                BookImage.objects.create(
                    book=book,
                    image=uploaded,
                    caption=f'Sample Image {idx + 1}',
                    sort_order=idx,
                )
            messages.success(request, f'Book "{book.title}" added to catalog.')
            return redirect('dashboard:book_list')
    else:
        form = BookForm()
    return render(request, 'dashboard/book_form.html', {'form': form, 'is_edit': False})


@staff_required
def book_edit(request, pk: int):
    book = get_object_or_404(Book.objects.prefetch_related('images'), pk=pk)
    if request.method == 'POST':
        form = BookForm(request.POST, request.FILES, instance=book)
        if form.is_valid():
            book = form.save()
            existing_count = book.images.count()
            for idx, uploaded in enumerate(request.FILES.getlist('gallery_images')):
                BookImage.objects.create(
                    book=book,
                    image=uploaded,
                    caption=f'Sample Image {existing_count + idx + 1}',
                    sort_order=existing_count + idx,
                )
            messages.success(request, f'Book "{book.title}" updated.')
            return redirect('dashboard:book_list')
    else:
        form = BookForm(instance=book)
    return render(request, 'dashboard/book_form.html', {'form': form, 'book': book, 'is_edit': True})


@staff_required
@require_POST
def book_delete(request, pk: int):
    book = get_object_or_404(Book, pk=pk)
    title = book.title
    book.delete()
    messages.success(request, f'Book "{title}" deleted.')
    return redirect('dashboard:book_list')


@staff_required
@require_POST
def book_image_delete(request, pk: int):
    image = get_object_or_404(BookImage, pk=pk)
    book_pk = image.book_id
    image.delete()
    messages.success(request, 'Gallery image removed.')
    return redirect('dashboard:book_edit', pk=book_pk)


# ---------- Order Management ----------

@staff_required
def order_list(request):
    status_filter = request.GET.get('status', '').strip().upper()
    payment_filter = request.GET.get('payment', '').strip().upper()
    q = request.GET.get('q', '').strip()

    orders = Order.objects.select_related('user').prefetch_related('payments')
    if status_filter and status_filter in dict(Order.STATUS_CHOICES):
        orders = orders.filter(status=status_filter)
    if payment_filter and payment_filter in dict(Order.PAYMENT_STATUS_CHOICES):
        orders = orders.filter(payment_status=payment_filter)
    if q:
        orders = orders.filter(
            Q(order_number__icontains=q)
            | Q(customer_name__icontains=q)
            | Q(email__icontains=q)
            | Q(phone__icontains=q)
        )

    return render(
        request,
        'dashboard/order_list.html',
        {
            'orders': orders,
            'status_filter': status_filter,
            'payment_filter': payment_filter,
            'q': q,
            'status_choices': Order.STATUS_CHOICES,
            'payment_choices': Order.PAYMENT_STATUS_CHOICES,
        },
    )


@staff_required
def order_detail(request, order_number: str):
    order = get_object_or_404(
        Order.objects.select_related('user', 'coupon').prefetch_related('items__book', 'payments'),
        order_number=order_number,
    )
    if request.method == 'POST':
        previous_status = order.status
        form = OrderStatusForm(request.POST, instance=order)
        if form.is_valid():
            with transaction.atomic():
                updated_order = form.save()
                if previous_status != Order.STATUS_CANCELLED and updated_order.status == Order.STATUS_CANCELLED:
                    updated_order.restore_stock()
            messages.success(
                request,
                f'Order {order.order_number} updated to "{updated_order.get_status_display()}".',
            )
            return redirect('dashboard:order_detail', order_number=order.order_number)
    else:
        form = OrderStatusForm(instance=order)

    return render(
        request,
        'dashboard/order_detail.html',
        {
            'order': order,
            'form': form,
            'payments': order.payments.all(),
        },
    )


# ---------- Coupons Management ----------

@staff_required
def coupon_list(request):
    if request.method == 'POST':
        form = CouponForm(request.POST)
        if form.is_valid():
            form.save()
            messages.success(request, 'Coupon created successfully.')
            return redirect('dashboard:coupon_list')
    else:
        form = CouponForm()

    coupons = Coupon.objects.all()
    return render(request, 'dashboard/coupon_list.html', {'coupons': coupons, 'form': form})


@staff_required
@require_POST
def coupon_delete(request, pk: int):
    coupon = get_object_or_404(Coupon, pk=pk)
    code = coupon.code
    coupon.delete()
    messages.success(request, f'Coupon "{code}" deleted.')
    return redirect('dashboard:coupon_list')
