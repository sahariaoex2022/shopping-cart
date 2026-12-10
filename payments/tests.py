from decimal import Decimal
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.urls import reverse

from books.models import Author, Book
from cart.models import Cart
from orders.models import Order, OrderItem

from .models import Payment

User = get_user_model()


@override_settings(
    SSLCOMMERZ_STORE_ID='testbox',
    SSLCOMMERZ_STORE_PASSWD='testpass',
    SSLCOMMERZ_IS_SANDBOX=True,
)
class SSLCommerzPaymentTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username='payer', email='payer@example.com', password='password123')
        self.author = Author.objects.create(name='Author')
        self.book = Book.objects.create(
            title='Django Payments',
            author=self.author,
            regular_price=Decimal('500.00'),
            stock=6,
        )
        self.cart = Cart.get_or_create_active(self.user)
        self.cart.add_book(self.book, quantity=2)

        self.order = Order.objects.create(
            user=self.user,
            customer_name='Payer User',
            email='payer@example.com',
            phone='01711111111',
            shipping_address='Gulshan 1',
            district='Dhaka',
            subtotal=Decimal('1000.00'),
            delivery_charge=Decimal('60.00'),
            total_amount=Decimal('1060.00'),
            payment_method=Order.PAYMENT_METHOD_SSLCOMMERZ,
        )
        OrderItem.objects.create(
            order=self.order,
            book=self.book,
            book_title=self.book.title,
            book_author=self.author.name,
            unit_price=Decimal('500.00'),
            quantity=2,
            subtotal=Decimal('1000.00'),
        )

    @patch('payments.sslcommerz.SSLCommerzClient.initiate_session')
    def test_initiate_payment_redirects_to_sslcommerz_gateway(self, mock_init):
        mock_init.return_value = {
            'status': 'SUCCESS',
            'GatewayPageURL': 'https://sandbox.sslcommerz.com/EasyCheckOut/testsession123',
        }
        self.client.login(username='payer', password='password123')
        resp = self.client.get(reverse('payments:initiate', args=[self.order.order_number]))
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(resp['Location'], 'https://sandbox.sslcommerz.com/EasyCheckOut/testsession123')
        self.assertEqual(Payment.objects.filter(order=self.order).count(), 1)

    @patch('payments.sslcommerz.SSLCommerzClient.validate_transaction')
    def test_success_callback_validates_server_side_before_marking_paid(self, mock_validate):
        payment = Payment.objects.create(
            order=self.order,
            gateway=Payment.GATEWAY_SSLCOMMERZ,
            amount=self.order.total_amount,
            currency='BDT',
        )
        mock_validate.return_value = {
            'status': 'VALID',
            'tran_id': payment.transaction_id,
            'val_id': 'VAL123456',
            'amount': '1060.00',
            'currency': 'BDT',
            'bank_tran_id': 'BANK999',
            'card_type': 'VISA-DBBL',
        }

        self.client.login(username='payer', password='password123')
        resp = self.client.post(
            reverse('payments:sslcommerz_success'),
            {'tran_id': payment.transaction_id, 'val_id': 'VAL123456'},
        )
        self.assertRedirects(resp, reverse('orders:order_detail', args=[self.order.order_number]))

        payment.refresh_from_db()
        self.order.refresh_from_db()
        self.book.refresh_from_db()

        self.assertEqual(payment.status, Payment.STATUS_VALIDATED)
        self.assertEqual(payment.val_id, 'VAL123456')
        self.assertEqual(self.order.payment_status, Order.PAYMENT_PAID)
        self.assertEqual(self.order.status, Order.STATUS_CONFIRMED)
        self.assertEqual(self.book.stock, 4)
        self.assertEqual(self.cart.items.count(), 0)

    @patch('payments.sslcommerz.SSLCommerzClient.validate_transaction')
    def test_tampered_amount_on_success_callback_is_rejected(self, mock_validate):
        payment = Payment.objects.create(
            order=self.order,
            gateway=Payment.GATEWAY_SSLCOMMERZ,
            amount=self.order.total_amount,
            currency='BDT',
        )
        # Attacker paid 10 BDT instead of 1060 BDT
        mock_validate.return_value = {
            'status': 'VALID',
            'tran_id': payment.transaction_id,
            'val_id': 'FAKEVAL',
            'amount': '10.00',
            'currency': 'BDT',
        }

        self.client.post(
            reverse('payments:sslcommerz_success'),
            {'tran_id': payment.transaction_id, 'val_id': 'FAKEVAL'},
        )

        payment.refresh_from_db()
        self.order.refresh_from_db()
        self.book.refresh_from_db()

        self.assertEqual(payment.status, Payment.STATUS_FAILED)
        self.assertEqual(self.order.payment_status, Order.PAYMENT_PENDING)
        self.assertEqual(self.order.status, Order.STATUS_PENDING)
        self.assertEqual(self.book.stock, 6)

    def test_fail_and_cancel_callbacks_update_statuses(self):
        p1 = Payment.objects.create(order=self.order, amount=self.order.total_amount)
        self.client.post(reverse('payments:sslcommerz_fail'), {'tran_id': p1.transaction_id})
        p1.refresh_from_db()
        self.order.refresh_from_db()
        self.assertEqual(p1.status, Payment.STATUS_FAILED)
        self.assertEqual(self.order.payment_status, Order.PAYMENT_FAILED)

        p2 = Payment.objects.create(order=self.order, amount=self.order.total_amount)
        self.client.post(reverse('payments:sslcommerz_cancel'), {'tran_id': p2.transaction_id})
        p2.refresh_from_db()
        self.order.refresh_from_db()
        self.assertEqual(p2.status, Payment.STATUS_CANCELLED)
        self.assertEqual(self.order.payment_status, Order.PAYMENT_CANCELLED)

    def test_spoofed_success_redirect_without_val_id_never_marks_paid(self):
        payment = Payment.objects.create(
            order=self.order,
            gateway=Payment.GATEWAY_SSLCOMMERZ,
            amount=self.order.total_amount,
            currency='BDT',
        )
        # Attacker hits success URL directly with only tran_id and no val_id
        self.client.get(reverse('payments:sslcommerz_success'), {'tran_id': payment.transaction_id})
        payment.refresh_from_db()
        self.order.refresh_from_db()
        self.assertEqual(payment.status, Payment.STATUS_FAILED)
        self.assertNotEqual(self.order.payment_status, Order.PAYMENT_PAID)
        self.assertEqual(self.order.status, Order.STATUS_PENDING)

    @patch('payments.sslcommerz.SSLCommerzClient.validate_transaction')
    def test_ipn_endpoint_validates_and_confirms_order(self, mock_validate):
        payment = Payment.objects.create(
            order=self.order,
            gateway=Payment.GATEWAY_SSLCOMMERZ,
            amount=self.order.total_amount,
            currency='BDT',
        )
        mock_validate.return_value = {
            'status': 'VALIDATED',
            'tran_id': payment.transaction_id,
            'val_id': 'IPNVAL777',
            'amount': '1060.00',
            'currency': 'BDT',
            'bank_tran_id': 'BANKIPN777',
            'card_type': 'BKASH-SANDBOX',
        }
        resp = self.client.post(
            reverse('payments:sslcommerz_ipn'),
            {'tran_id': payment.transaction_id, 'val_id': 'IPNVAL777'},
        )
        self.assertEqual(resp.status_code, 200)
        self.order.refresh_from_db()
        self.assertEqual(self.order.payment_status, Order.PAYMENT_PAID)
        self.assertEqual(self.order.status, Order.STATUS_CONFIRMED)
