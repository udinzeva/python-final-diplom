from django.urls import path, include
from .views import (RegisterView,
                    ConfirmEmailView,
                    LoginView,
                    ShopView,
                    CategoryView,
                    ProductInfoView,
                    BasketView,
                    ContactView,
                    OrderView)

urlpatterns = [
    path('user/register',
         RegisterView.as_view(),
         name='user-register'),

    path('user/register/confirm',
         ConfirmEmailView.as_view(),
         name='user-register-confirm'),

    path('user/login', LoginView.as_view()),

    path('user/password_reset/',
         include('django_rest_passwordreset.urls'),
         name='password-reset'),

    path('shops', ShopView.as_view(), name='shops'),

    path('categories', CategoryView.as_view(), name='categories'),

    path('products', ProductInfoView.as_view(), name='products'),

    path('basket', BasketView.as_view(), name='basket'),

    path('user/contact', ContactView.as_view(), name='user-contact'),

    path('order', OrderView.as_view(), name='order'),
]

