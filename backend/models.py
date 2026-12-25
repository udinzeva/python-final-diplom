from django.db import models
from django.contrib.auth.models import AbstractUser
from django.conf import settings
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


class Shop(models.Model):
    """Магазин поставщика"""

    name = models.CharField(max_length=100)
    url = models.URLField(blank=True)
    state = models.BooleanField(default=True)

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='shop'
    )

    def __str__(self):
        return self.name


class Category(models.Model):
    """Категория товаров"""

    name = models.CharField(
        max_length=100,
        unique=True
    )

    shops = models.ManyToManyField(
        Shop,
        related_name='categories',
        blank=True
    )

    def __str__(self):
        return self.name


