from django.urls import path

from . import views

app_name = 'payments'

urlpatterns = [
    path('initiate/<str:order_number>/', views.initiate_payment, name='initiate'),
    path('sslcommerz/success/', views.payment_success, name='sslcommerz_success'),
    path('sslcommerz/fail/', views.payment_fail, name='sslcommerz_fail'),
    path('sslcommerz/cancel/', views.payment_cancel, name='sslcommerz_cancel'),
    path('sslcommerz/ipn/', views.payment_ipn, name='sslcommerz_ipn'),
    path('sslcommerz/sandbox-demo/<str:tran_id>/', views.sandbox_demo, name='sandbox_demo'),
]
