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


class Product(models.Model):
    """Товар в общем каталоге"""

    name = models.CharField(max_length=255)
    description = models.TextField(blank=True)

    category = models.ForeignKey(
        Category,
        on_delete=models.PROTECT,
        related_name='products'
    )

    def __str__(self):
        return self.name


class ProductInfo(models.Model):
    """Предложение товара от конкретного поставщика"""

    product = models.ForeignKey(
        Product,
        on_delete=models.PROTECT,
        related_name='product_infos'
    )

    shop = models.ForeignKey(
        Shop,
        on_delete=models.PROTECT,
        related_name='product_infos'
    )

    external_id = models.PositiveIntegerField()
    model = models.CharField(max_length=255, blank=True)
    quantity = models.PositiveIntegerField()
    price = models.DecimalField(max_digits=12, decimal_places=2)
    price_rrc = models.DecimalField(max_digits=12, decimal_places=2)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=['shop', 'external_id'],
                name='unique_shop_external_id'
            )
        ]

    def __str__(self):
        return str(self.external_id)


class Parameter(models.Model):
    """Название характеристики товара"""

    name = models.CharField(
        max_length=100,
        unique=True
    )

    def __str__(self):
        return self.name


class ProductParameter(models.Model):
    """Значение характеристики предложения поставщика"""

    product_info = models.ForeignKey(
        ProductInfo,
        on_delete=models.CASCADE,
        related_name='product_parameters'
    )

    parameter = models.ForeignKey(
        Parameter,
        on_delete=models.CASCADE,
        related_name='product_parameters'
    )

    value = models.CharField(max_length=255)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=['product_info', 'parameter'],
                name='unique_product_parameter'
            )
        ]

    def __str__(self):
        return f'{self.parameter}: {self.value}'