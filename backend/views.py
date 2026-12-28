from secrets import token_bytes

from django.shortcuts import render

from django.core.mail import send_mail
from django.db import transaction
from django.db.models import Q
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.permissions import AllowAny
from rest_framework.authtoken.models import Token
from rest_framework import status
from .models import ConfirmEmailToken, Shop, Category, ProductInfo
from .serializers import (RegisterSerializer,
                          ConfirmEmailSerializer,
                          LoginSerializer,
                          ShopSerializer,
                          CategorySerializer,
                          ProductInfoSerializer,
                          ProductFilterSerializer)


class RegisterView(APIView):
    """Регистрация нового пользователя"""

    permission_classes = [AllowAny]

    @transaction.atomic
    def post(self, request):
        serializer = RegisterSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        user = serializer.save()

        # Создаем токен подтверждения email
        token = ConfirmEmailToken.objects.create(user=user)

        # Отправляем письмо с токеном
        send_mail(
            subject='Подтверждение регистрации',
            message=f'Ваш токен подтверждения: {token.key}',
            from_email=None,
            recipient_list=[user.email]
        )

        return Response(
            {'message': 'Подтвердите электронную почту'},
            status=status.HTTP_201_CREATED
        )


class ConfirmEmailView(APIView):
    """Подтверждение email"""

    permission_classes = [AllowAny]

    @transaction.atomic
    def post(self, request):
        serializer = ConfirmEmailSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        try:
            token = ConfirmEmailToken.objects.get(
                user__email=serializer.validated_data['email'],
                key=serializer.validated_data['token'],
                user__is_active=False,
            )
        except ConfirmEmailToken.DoesNotExist:
            return Response(
                {'error': 'Неверный email или токен'},
                status=status.HTTP_400_BAD_REQUEST
            )

        # Активируем пользователя
        user = token.user
        user.is_active = True
        user.save(update_fields=['is_active'])

        # Удаляем использованный токен
        token.delete()

        return Response(
            {'message': 'Email успешно подтвержден'},
            status=status.HTTP_200_OK
        )


class LoginView(APIView):
    """Вход пользователя и получение токена"""

    permission_classes = [AllowAny]

    def post(self, request):
        serializer = LoginSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        user = serializer.validated_data['user']

        token, created = Token.objects.get_or_create(user=user)

        return Response({'token': token.key})


class ShopView(APIView):
    """Получение списка доступных магазинов"""

    permission_classes = [AllowAny]

    def get(self, request):
        shops = Shop.objects.filter(state=True)
        serializer = ShopSerializer(shops, many=True)

        return Response(serializer.data)


class CategoryView(APIView):
    """Получение списка категроий товаров"""

    permission_classes = [AllowAny]

    def get(self, request):
        categories = Category.objects.all()
        serializer = CategorySerializer(categories, many=True)

        return Response(serializer.data)


class ProductInfoView(APIView):
    """Получение списка товаров с фильтрацией и поиском"""

    permission_classes = [AllowAny]

    def get(self, request):
        # Проверяем параметры запроса
        filters = ProductFilterSerializer(
            data=request.query_params
        )
        filters.is_valid(raise_exception=True)

        # Получаем предложения вместе со связанными данными
        products = ProductInfo.objects.filter(
            shop__state=True,
            quantity__gt=0
        ).select_related(
            'product__category',
            'shop'
        ).prefetch_related(
            'product_parameters__parameter'
        )

        shop_id = filters.validated_data.get('shop_id')
        category_id = filters.validated_data.get('category_id')
        search = filters.validated_data.get('search')

        # Фильтрация по магазину
        if shop_id:
            products = products.filter(shop_id=shop_id)

        # Фильтрация по категории
        if category_id:
            products = products.filter(product__category_id=category_id)

        # Поиск по названию, описанию или модели
        if search:
            products = products.filter(
                Q(product__name__icontains=search) |
                Q(product__description__icontains=search) |
                Q(model__icontains=search)
            )

        serializer = ProductInfoSerializer(
            products,
            many=True
        )

        return Response(serializer.data)
