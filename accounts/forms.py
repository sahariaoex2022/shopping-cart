from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.forms import (
    AuthenticationForm,
    PasswordChangeForm,
    PasswordResetForm,
    SetPasswordForm,
    UserCreationForm,
)

from .models import Address, Profile

User = get_user_model()

INPUT_CSS = (
    'w-full rounded-xl border border-slate-300 dark:border-gray-600 bg-white dark:bg-slate-700 '
    'px-3.5 py-2.5 text-sm text-slate-900 dark:text-gray-100 placeholder-slate-400 '
    'focus:border-emerald-500 focus:outline-none focus:ring-2 focus:ring-emerald-200 transition'
)


class StyledMixin:
    def _apply_styling(self):
        for field in self.fields.values():
            if isinstance(field.widget, forms.CheckboxInput):
                field.widget.attrs.setdefault(
                    'class',
                    'h-4 w-4 rounded border-slate-300 text-emerald-600 focus:ring-emerald-500',
                )
            elif isinstance(field.widget, forms.FileInput):
                field.widget.attrs.setdefault(
                    'class',
                    'block w-full text-sm text-slate-600 file:mr-3 file:rounded-lg file:border-0 file:bg-emerald-50 file:px-3.5 file:py-2 file:text-sm file:font-semibold file:text-emerald-700 hover:file:bg-emerald-100',
                )
            else:
                field.widget.attrs.setdefault('class', INPUT_CSS)


class RegisterForm(StyledMixin, UserCreationForm):
    first_name = forms.CharField(max_length=100, required=True, label='First Name')
    last_name = forms.CharField(max_length=100, required=False, label='Last Name')
    email = forms.EmailField(required=True, label='Email Address')
    phone = forms.CharField(max_length=25, required=False, label='Phone Number')

    class Meta:
        model = User
        fields = ['username', 'first_name', 'last_name', 'email', 'phone', 'password1', 'password2']

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._apply_styling()

    def clean_email(self):
        email = self.cleaned_data['email'].strip().lower()
        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError('An account with this email already exists.')
        return email

    def save(self, commit=True):
        user = super().save(commit=False)
        user.first_name = self.cleaned_data['first_name'].strip()
        user.last_name = self.cleaned_data.get('last_name', '').strip()
        user.email = self.cleaned_data['email'].strip().lower()
        if commit:
            user.save()
            profile, _ = Profile.objects.get_or_create(user=user)
            profile.phone = self.cleaned_data.get('phone', '').strip()
            profile.save()
        return user


class StyledAuthenticationForm(StyledMixin, AuthenticationForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._apply_styling()


class StyledPasswordChangeForm(StyledMixin, PasswordChangeForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._apply_styling()


class StyledPasswordResetForm(StyledMixin, PasswordResetForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._apply_styling()


class StyledSetPasswordForm(StyledMixin, SetPasswordForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._apply_styling()


class UserUpdateForm(StyledMixin, forms.ModelForm):
    class Meta:
        model = User
        fields = ['first_name', 'last_name', 'email']

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._apply_styling()


class ProfileUpdateForm(StyledMixin, forms.ModelForm):
    class Meta:
        model = Profile
        fields = ['phone', 'bio', 'avatar']
        widgets = {
            'bio': forms.Textarea(attrs={'rows': 3}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._apply_styling()


class AddressForm(StyledMixin, forms.ModelForm):
    class Meta:
        model = Address
        fields = [
            'label',
            'full_name',
            'email',
            'phone',
            'address_line',
            'district',
            'postal_code',
            'is_default',
        ]
        widgets = {
            'address_line': forms.Textarea(attrs={'rows': 3, 'placeholder': 'House, Road, Area...'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._apply_styling()
