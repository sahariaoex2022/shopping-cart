from django import forms

from accounts.models import DISTRICT_CHOICES

from .models import Order

INPUT_CSS = (
    'w-full rounded-xl border border-slate-300 dark:border-gray-600 bg-white dark:bg-slate-700 '
    'px-3.5 py-2.5 text-sm text-slate-900 dark:text-gray-100 placeholder-slate-400 '
    'focus:border-emerald-500 focus:outline-none focus:ring-2 focus:ring-emerald-200 transition'
)


class CheckoutForm(forms.Form):
    customer_name = forms.CharField(
        max_length=150,
        label='Full Name',
        widget=forms.TextInput(attrs={'class': INPUT_CSS, 'placeholder': 'Your full name'}),
    )
    email = forms.EmailField(
        label='Email Address',
        widget=forms.EmailInput(attrs={'class': INPUT_CSS, 'placeholder': 'you@example.com'}),
    )
    phone = forms.CharField(
        max_length=25,
        label='Phone Number',
        widget=forms.TextInput(attrs={'class': INPUT_CSS, 'placeholder': '01XXXXXXXXX'}),
    )
    district = forms.ChoiceField(
        choices=DISTRICT_CHOICES,
        label='District / City',
        widget=forms.Select(attrs={'class': INPUT_CSS, 'id': 'id_district'}),
    )
    shipping_address = forms.CharField(
        label='Shipping Address',
        widget=forms.Textarea(
            attrs={
                'class': INPUT_CSS,
                'rows': 3,
                'placeholder': 'House, Road, Block, Area...',
            }
        ),
    )
    order_notes = forms.CharField(
        required=False,
        label='Order Notes (Optional)',
        widget=forms.Textarea(
            attrs={
                'class': INPUT_CSS,
                'rows': 2,
                'placeholder': 'Delivery instructions, preferred time, etc.',
            }
        ),
    )
    payment_method = forms.ChoiceField(
        choices=Order.PAYMENT_METHOD_CHOICES,
        initial=Order.PAYMENT_METHOD_SSLCOMMERZ,
        widget=forms.RadioSelect,
    )
    save_address = forms.BooleanField(
        required=False,
        initial=True,
        label='Save this shipping address to my account',
        widget=forms.CheckboxInput(
            attrs={'class': 'h-4 w-4 rounded border-slate-300 text-emerald-600 focus:ring-emerald-500'}
        ),
    )
