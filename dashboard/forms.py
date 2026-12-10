from django import forms

from books.models import Author, Book, Category
from orders.models import Coupon, Order

INPUT_CSS = (
    'w-full rounded-xl border border-slate-300 dark:border-gray-600 bg-white dark:bg-slate-700 '
    'px-3.5 py-2.5 text-sm text-slate-900 dark:text-gray-100 placeholder-slate-400 '
    'focus:border-emerald-500 focus:outline-none focus:ring-2 focus:ring-emerald-200 transition'
)
FILE_CSS = (
    'block w-full text-sm text-slate-600 file:mr-3 file:rounded-lg file:border-0 '
    'file:bg-emerald-50 file:px-3.5 file:py-2 file:text-sm file:font-semibold '
    'file:text-emerald-700 hover:file:bg-emerald-100'
)
CHECKBOX_CSS = 'h-4 w-4 rounded border-slate-300 text-emerald-600 focus:ring-emerald-500'


class StyledFormMixin:
    def _style_fields(self):
        for field in self.fields.values():
            if isinstance(field.widget, forms.CheckboxInput):
                field.widget.attrs.setdefault('class', CHECKBOX_CSS)
            elif isinstance(field.widget, forms.FileInput):
                field.widget.attrs.setdefault('class', FILE_CSS)
            else:
                field.widget.attrs.setdefault('class', INPUT_CSS)


class CategoryForm(StyledFormMixin, forms.ModelForm):
    class Meta:
        model = Category
        fields = ['name', 'slug', 'description']
        widgets = {
            'description': forms.Textarea(attrs={'rows': 3}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['slug'].required = False
        self.fields['slug'].help_text = 'Leave blank to auto-generate from name.'
        self._style_fields()


class AuthorForm(StyledFormMixin, forms.ModelForm):
    class Meta:
        model = Author
        fields = ['name', 'slug', 'bio', 'photo']
        widgets = {
            'bio': forms.Textarea(attrs={'rows': 4}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['slug'].required = False
        self.fields['slug'].help_text = 'Leave blank to auto-generate from name.'
        self._style_fields()


class BookForm(StyledFormMixin, forms.ModelForm):
    class Meta:
        model = Book
        fields = [
            'title',
            'slug',
            'author',
            'co_authors',
            'category',
            'publisher',
            'edition',
            'book_format',
            'isbn',
            'publication_year',
            'regular_price',
            'discount_price',
            'stock',
            'cover_image',
            'synopsis',
            'is_featured',
            'is_trending',
            'is_special_offer',
        ]
        widgets = {
            'synopsis': forms.Textarea(attrs={'rows': 4}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['slug'].required = False
        self.fields['slug'].help_text = 'Leave blank to auto-generate from title.'
        self._style_fields()


class OrderStatusForm(StyledFormMixin, forms.ModelForm):
    class Meta:
        model = Order
        fields = ['status', 'payment_status', 'customer_name', 'phone', 'shipping_address', 'district']
        widgets = {
            'shipping_address': forms.Textarea(attrs={'rows': 2}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._style_fields()


class CouponForm(StyledFormMixin, forms.ModelForm):
    class Meta:
        model = Coupon
        fields = ['code', 'discount_type', 'discount_value', 'min_order_amount', 'is_active', 'expires_at']
        widgets = {
            'expires_at': forms.DateTimeInput(attrs={'type': 'datetime-local'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._style_fields()
