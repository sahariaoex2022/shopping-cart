from decimal import Decimal
import logging
from typing import Any

from django.conf import settings
from django.core.signing import BadSignature, SignatureExpired, TimestampSigner
import requests

logger = logging.getLogger(__name__)

SANDBOX_INIT_URL = 'https://sandbox.sslcommerz.com/gwprocess/v4/api.php'
LIVE_INIT_URL = 'https://securepay.sslcommerz.com/gwprocess/v4/api.php'

SANDBOX_VALIDATION_URL = 'https://sandbox.sslcommerz.com/validator/api/validationserverAPI.php'
LIVE_VALIDATION_URL = 'https://securepay.sslcommerz.com/validator/api/validationserverAPI.php'


class SSLCommerzError(Exception):
    """Raised when SSLCommerz initiation or validation fails."""


class SSLCommerzClient:
    """Wrapper around the SSLCommerz Sandbox / Live HTTP APIs."""

    def __init__(self) -> None:
        self.store_id = getattr(settings, 'SSLCOMMERZ_STORE_ID', '').strip()
        self.store_passwd = getattr(settings, 'SSLCOMMERZ_STORE_PASSWD', '').strip()
        self.is_sandbox = getattr(settings, 'SSLCOMMERZ_IS_SANDBOX', True)

    @property
    def is_configured(self) -> bool:
        return bool(self.store_id and self.store_passwd)

    @property
    def init_url(self) -> str:
        return SANDBOX_INIT_URL if self.is_sandbox else LIVE_INIT_URL

    @property
    def validation_url(self) -> str:
        return SANDBOX_VALIDATION_URL if self.is_sandbox else LIVE_VALIDATION_URL

    def initiate_session(
        self,
        *,
        order,
        payment,
        success_url: str,
        fail_url: str,
        cancel_url: str,
        ipn_url: str,
    ) -> dict[str, Any]:
        if not self.is_configured:
            raise SSLCommerzError('SSLCommerz credentials are not configured.')

        item_titles = ', '.join(item.book_title for item in order.items.all())[:240] or 'BookNest Order'
        total_qty = sum(item.quantity for item in order.items.all()) or 1
        payload = {
            'store_id': self.store_id,
            'store_passwd': self.store_passwd,
            'total_amount': f'{payment.amount:.2f}',
            'currency': payment.currency,
            'tran_id': payment.transaction_id,
            'success_url': success_url,
            'fail_url': fail_url,
            'cancel_url': cancel_url,
            'ipn_url': ipn_url,
            'shipping_method': 'Courier',
            'num_of_item': str(total_qty),
            'product_name': item_titles,
            'product_category': 'Books',
            'product_profile': 'physical-goods',
            'cus_name': order.customer_name,
            'cus_email': order.email,
            'cus_add1': order.shipping_address[:200],
            'cus_city': order.district,
            'cus_state': order.district,
            'cus_postcode': '1000',
            'cus_country': 'Bangladesh',
            'cus_phone': order.phone,
            'ship_name': order.customer_name,
            'ship_add1': order.shipping_address[:200],
            'ship_city': order.district,
            'ship_state': order.district,
            'ship_postcode': '1000',
            'ship_country': 'Bangladesh',
            'value_a': order.order_number,
        }

        try:
            response = requests.post(self.init_url, data=payload, timeout=20)
            response.raise_for_status()
            data = response.json()
        except requests.RequestException as exc:
            logger.exception('SSLCommerz initiation HTTP error')
            raise SSLCommerzError(f'Could not reach SSLCommerz gateway: {exc}') from exc
        except ValueError as exc:
            raise SSLCommerzError('Invalid JSON response from SSLCommerz gateway.') from exc

        if data.get('status') != 'SUCCESS' or not data.get('GatewayPageURL'):
            reason = data.get('failedreason') or 'Gateway session initialization failed.'
            raise SSLCommerzError(reason)

        return data

    def validate_transaction(self, val_id: str) -> dict[str, Any]:
        if not val_id:
            raise SSLCommerzError('Missing validation ID (val_id).')

        if not self.is_configured:
            raise SSLCommerzError('SSLCommerz credentials are not configured.')

        params = {
            'val_id': val_id,
            'store_id': self.store_id,
            'store_passwd': self.store_passwd,
            'format': 'json',
        }

        try:
            response = requests.get(self.validation_url, params=params, timeout=20)
            response.raise_for_status()
            return response.json()
        except requests.RequestException as exc:
            logger.exception('SSLCommerz validation HTTP error')
            raise SSLCommerzError(f'SSLCommerz validation request failed: {exc}') from exc
        except ValueError as exc:
            raise SSLCommerzError('Invalid JSON from SSLCommerz validation API.') from exc


def generate_sandbox_demo_val_id(transaction_id: str, amount: Decimal) -> str:
    """Create a cryptographically signed validation token for local DEBUG demo mode only."""
    signer = TimestampSigner(salt='booknest-sslcommerz-demo')
    return signer.sign(f'{transaction_id}:{amount:.2f}')


def verify_sandbox_demo_val_id(val_id: str, expected_tran_id: str, expected_amount: Decimal) -> dict[str, Any]:
    """Server-side verifier for local DEBUG demo simulator (never enabled in production)."""
    if not settings.DEBUG:
        raise SSLCommerzError('Demo simulator validation is disabled in production.')
    signer = TimestampSigner(salt='booknest-sslcommerz-demo')
    try:
        unsigned = signer.unsign(val_id, max_age=1800)
    except (BadSignature, SignatureExpired) as exc:
        raise SSLCommerzError('Invalid or expired sandbox demo validation token.') from exc

    tran_id, amount_str = unsigned.split(':', 1)
    if tran_id != expected_tran_id or Decimal(amount_str) != expected_amount:
        raise SSLCommerzError('Validation token mismatch.')

    return {
        'status': 'VALID',
        'tran_id': tran_id,
        'val_id': val_id,
        'amount': f'{expected_amount:.2f}',
        'currency': 'BDT',
        'bank_tran_id': f'SANDBOX-BANK-{tran_id[-8:]}',
        'card_type': 'VISA-SANDBOX-DEMO',
        'mode': 'LOCAL_DEBUG_SIMULATOR',
    }
