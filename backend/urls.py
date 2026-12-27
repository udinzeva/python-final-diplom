from django.urls import path
from .views import RegisterView, ConfirmEmailView


urlpatterns = [
    path('user/register', RegisterView.as_view(), name='user-register'),
    path('user/register/confirm',
         ConfirmEmailView.as_view(),
         name='user-register-confirm'),
]

