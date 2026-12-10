from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from .models import Address, Profile

User = get_user_model()


class AccountsTests(TestCase):
    def test_user_registration_creates_profile_and_logs_in(self):
        resp = self.client.post(
            reverse('accounts:register'),
            {
                'username': 'newreader',
                'first_name': 'Nadia',
                'last_name': 'Islam',
                'email': 'nadia@example.com',
                'phone': '01712345678',
                'password1': 'StrongPass123!',
                'password2': 'StrongPass123!',
            },
        )
        self.assertRedirects(resp, reverse('books:home'))
        user = User.objects.get(username='newreader')
        self.assertEqual(user.email, 'nadia@example.com')
        self.assertTrue(Profile.objects.filter(user=user, phone='01712345678').exists())

    def test_profile_edit_and_address_crud(self):
        user = User.objects.create_user(username='karim', email='k@example.com', password='password123')
        self.client.login(username='karim', password='password123')

        resp = self.client.post(
            reverse('accounts:profile_edit'),
            {
                'first_name': 'Karim',
                'last_name': 'Uddin',
                'email': 'karim@example.com',
                'phone': '01811112222',
                'bio': 'Book lover',
            },
        )
        self.assertRedirects(resp, reverse('accounts:profile'))
        user.refresh_from_db()
        self.assertEqual(user.first_name, 'Karim')
        self.assertEqual(user.profile.phone, '01811112222')

        # Add address
        self.client.post(
            reverse('accounts:address_add'),
            {
                'label': 'Home',
                'full_name': 'Karim Uddin',
                'email': 'karim@example.com',
                'phone': '01811112222',
                'address_line': '12 Mirpur Road',
                'district': 'Dhaka',
                'postal_code': '1216',
                'is_default': True,
            },
        )
        addr = Address.objects.get(user=user)
        self.assertEqual(addr.district, 'Dhaka')

        # Delete address
        self.client.post(reverse('accounts:address_delete', args=[addr.pk]))
        self.assertFalse(Address.objects.filter(pk=addr.pk).exists())

    def test_password_reset_page_loads(self):
        resp = self.client.get(reverse('accounts:password_reset'))
        self.assertEqual(resp.status_code, 200)
