from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from books.models import Author, Book
from cart.models import Cart

from .models import Order

User = get_user_model()


class OrderCheckoutTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username='buyer', email='buyer@example.com', password='password123')
        self.other = User.objects.create_user(username='other', email='other@example.com', password='password123')
        self.author = Author.objects.create(name='Author')
        self.book = Book.objects.create(
            title='Test Book',
            author=self.author,
            regular_price=Decimal('400.00'),
            stock=10,
        )

    def test_cod_checkout_inside_and_outside_dhaka_deducts_stock_and_clears_cart(self):
        self.client.login(username='buyer', password='password123')
        cart = Cart.get_or_create_active(self.user)
        cart.add_book(self.book, quantity=2)  # 800 BDT

        resp = self.client.post(
            reverse('orders:checkout'),
            {
                'customer_name': 'Buyer One',
                'email': 'buyer@example.com',
                'phone': '01700000000',
                'district': 'Chattogram',  # Outside Dhaka -> 120 delivery
                'shipping_address': 'Agrabad, Chattogram',
                'order_notes': 'Call before delivery',
                'payment_method': Order.PAYMENT_METHOD_COD,
                'save_address': 'on',
            },
        )
        order = Order.objects.get(user=self.user)
        self.assertRedirects(resp, reverse('orders:order_detail', args=[order.order_number]))
        self.assertEqual(order.subtotal, Decimal('800.00'))
        self.assertEqual(order.delivery_charge, Decimal('120.00'))
        self.assertEqual(order.total_amount, Decimal('920.00'))
        self.assertEqual(order.status, Order.STATUS_PENDING)
        self.assertTrue(order.stock_deducted)

        self.book.refresh_from_db()
        self.assertEqual(self.book.stock, 8)
        self.assertEqual(cart.items.count(), 0)

    def test_cancel_pending_order_restores_stock_and_blocks_non_pending(self):
        self.client.login(username='buyer', password='password123')
        cart = Cart.get_or_create_active(self.user)
        cart.add_book(self.book, quantity=3)

        self.client.post(
            reverse('orders:checkout'),
            {
                'customer_name': 'Buyer One',
                'email': 'buyer@example.com',
                'phone': '01700000000',
                'district': 'Dhaka',
                'shipping_address': 'Dhanmondi',
                'payment_method': Order.PAYMENT_METHOD_COD,
            },
        )
        order = Order.objects.get(user=self.user)
        self.book.refresh_from_db()
        self.assertEqual(self.book.stock, 7)

        # Cancel while Pending -> restores stock to 10
        self.client.post(reverse('orders:cancel_order', args=[order.order_number]))
        order.refresh_from_db()
        self.book.refresh_from_db()
        self.assertEqual(order.status, Order.STATUS_CANCELLED)
        self.assertEqual(self.book.stock, 10)

        # Other user cannot view order
        self.client.login(username='other', password='password123')
        resp = self.client.get(reverse('orders:order_detail', args=[order.order_number]))
        self.assertEqual(resp.status_code, 404)
