from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from books.models import Author, Book, Category
from orders.models import Order, OrderItem

User = get_user_model()


class DashboardTests(TestCase):
    def setUp(self):
        self.staff = User.objects.create_user(
            username='adminuser',
            password='password123',
            is_staff=True,
        )
        self.customer = User.objects.create_user(
            username='regularuser',
            password='password123',
            is_staff=False,
        )
        self.category = Category.objects.create(name='Tech')
        self.author = Author.objects.create(name='Jane Doe')
        self.book = Book.objects.create(
            title='Mastering Django',
            author=self.author,
            category=self.category,
            regular_price=Decimal('500.00'),
            stock=3,
        )

    def test_non_staff_forbidden_from_dashboard(self):
        self.client.login(username='regularuser', password='password123')
        resp = self.client.get(reverse('dashboard:home'))
        self.assertEqual(resp.status_code, 403)

    def test_staff_dashboard_overview_and_crud(self):
        self.client.login(username='adminuser', password='password123')

        resp = self.client.get(reverse('dashboard:home'))
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.context['total_books'], 1)
        self.assertEqual(resp.context['total_customers'], 1)

        # Create category
        self.client.post(
            reverse('dashboard:category_create'),
            {'name': 'History', 'description': 'World history'},
        )
        self.assertTrue(Category.objects.filter(name='History').exists())

        # Create author
        self.client.post(
            reverse('dashboard:author_create'),
            {'name': 'New Author', 'bio': 'Bio text'},
        )
        new_author = Author.objects.get(name='New Author')

        # Create book
        self.client.post(
            reverse('dashboard:book_create'),
            {
                'title': 'New Book',
                'author': new_author.pk,
                'category': self.category.pk,
                'publisher': 'Press',
                'edition': '1st',
                'book_format': Book.FORMAT_PAPERBACK,
                'regular_price': '350.00',
                'discount_price': '300.00',
                'stock': '12',
            },
        )
        self.assertTrue(Book.objects.filter(title='New Book').exists())

    def test_admin_order_status_update_and_cancellation_stock_restore(self):
        order = Order.objects.create(
            user=self.customer,
            customer_name='Regular User',
            email='reg@example.com',
            phone='01700000000',
            shipping_address='Dhaka',
            district='Dhaka',
            subtotal=Decimal('500.00'),
            delivery_charge=Decimal('60.00'),
            total_amount=Decimal('560.00'),
        )
        OrderItem.objects.create(
            order=order,
            book=self.book,
            book_title=self.book.title,
            book_author=self.author.name,
            unit_price=Decimal('500.00'),
            quantity=1,
            subtotal=Decimal('500.00'),
        )
        order.deduct_stock()
        self.book.refresh_from_db()
        self.assertEqual(self.book.stock, 2)

        self.client.login(username='adminuser', password='password123')
        self.client.post(
            reverse('dashboard:order_detail', args=[order.order_number]),
            {
                'status': Order.STATUS_CANCELLED,
                'payment_status': Order.PAYMENT_CANCELLED,
                'customer_name': order.customer_name,
                'phone': order.phone,
                'shipping_address': order.shipping_address,
                'district': order.district,
            },
        )
        order.refresh_from_db()
        self.book.refresh_from_db()
        self.assertEqual(order.status, Order.STATUS_CANCELLED)
        self.assertEqual(self.book.stock, 3)
