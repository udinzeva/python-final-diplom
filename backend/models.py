from django.db import models
from django.contrib.auth.models import AbstractUser
from .managers import UserManager

# Типы пользователей сервиса
USER_TYPE_CHOICES = (
    ('shop', 'Поставщик'),
    ('buyer', 'Покупатель')
)

class User(AbstractUser):
    """Модель пользователя сервиса закупок"""

    # Для входа используем электронную почту
    username = None
    email = models.EmailField(unique=True)

    company = models.CharField(max_length=100, blank=True)
    position = models.CharField(max_length=100, blank=True)

    type = models.CharField(
        max_length=5,
        choices=USER_TYPE_CHOICES,
        default='buyer'
    )

    USERNAME_FIELD = 'email'
    REQUIRED_FIELDS = []

    def __str__(self):
        return self.email

    objects = UserManager()

