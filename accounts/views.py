from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from .forms import AddressForm, ProfileUpdateForm, RegisterForm, UserUpdateForm
from .models import Address, Profile


def register(request):
    if request.user.is_authenticated:
        return redirect('books:home')

    if request.method == 'POST':
        form = RegisterForm(request.POST)
        if form.is_valid():
            user = form.save()
            login(request, user)
            messages.success(request, f'Welcome to BookNest, {user.first_name or user.username}!')
            return redirect('books:home')
    else:
        form = RegisterForm()

    return render(request, 'accounts/register.html', {'form': form})


@login_required
def profile(request):
    user_profile, _ = Profile.objects.get_or_create(user=request.user)
    addresses = request.user.addresses.all()
    recent_orders = request.user.orders.all()[:5]
    return render(
        request,
        'accounts/profile.html',
        {
            'profile': user_profile,
            'addresses': addresses,
            'recent_orders': recent_orders,
        },
    )


@login_required
def profile_edit(request):
    user_profile, _ = Profile.objects.get_or_create(user=request.user)
    if request.method == 'POST':
        user_form = UserUpdateForm(request.POST, instance=request.user)
        profile_form = ProfileUpdateForm(request.POST, request.FILES, instance=user_profile)
        if user_form.is_valid() and profile_form.is_valid():
            user_form.save()
            profile_form.save()
            messages.success(request, 'Your profile has been updated successfully.')
            return redirect('accounts:profile')
    else:
        user_form = UserUpdateForm(instance=request.user)
        profile_form = ProfileUpdateForm(instance=user_profile)

    return render(
        request,
        'accounts/profile_edit.html',
        {
            'user_form': user_form,
            'profile_form': profile_form,
        },
    )


@login_required
def address_add(request):
    if request.method == 'POST':
        form = AddressForm(request.POST)
        if form.is_valid():
            address = form.save(commit=False)
            address.user = request.user
            if not request.user.addresses.exists():
                address.is_default = True
            address.save()
            messages.success(request, 'Shipping address saved.')
            return redirect('accounts:profile')
    else:
        profile_obj, _ = Profile.objects.get_or_create(user=request.user)
        form = AddressForm(
            initial={
                'full_name': request.user.get_full_name() or request.user.username,
                'email': request.user.email,
                'phone': profile_obj.phone,
            }
        )
    return render(request, 'accounts/address_form.html', {'form': form, 'is_edit': False})


@login_required
def address_edit(request, pk: int):
    address = get_object_or_404(Address, pk=pk, user=request.user)
    if request.method == 'POST':
        form = AddressForm(request.POST, instance=address)
        if form.is_valid():
            form.save()
            messages.success(request, 'Address updated successfully.')
            return redirect('accounts:profile')
    else:
        form = AddressForm(instance=address)
    return render(request, 'accounts/address_form.html', {'form': form, 'is_edit': True})


@login_required
@require_POST
def address_delete(request, pk: int):
    address = get_object_or_404(Address, pk=pk, user=request.user)
    address.delete()
    messages.success(request, 'Address deleted.')
    return redirect('accounts:profile')
