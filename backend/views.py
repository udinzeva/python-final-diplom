import json
from dataclasses import field

from django.core.mail import send_mail
from django.db import transaction
from django.db.models import Q
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.authtoken.models import Token
from rest_framework.exceptions import ValidationError
from rest_framework.generics import get_object_or_404
from rest_framework import status
from rest_framework import serializers
from .models import (
    ConfirmEmailToken,
    Shop,
    Category,
    ProductInfo,
    Order,
    OrderItem,
    Contact
)
from .serializers import (
    RegisterSerializer,
    ConfirmEmailSerializer,
    LoginSerializer,
    ShopSerializer,
    CategorySerializer,
    ProductInfoSerializer,
    ProductFilterSerializer,
    BasketAddItemSerializers,
    BasketSerializer,
    BasketUpdateItemSerializers,
    ContactSerializer
)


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


class BasketView(APIView):
    """Управление корзиной покупателя"""

    permission_classes = [IsAuthenticated]


    def get(self, request):
        # Проверяем роль пользователя
        if request.user.type != 'buyer':
            return Response(
                {'error': 'Доступ разрешен только покупателям'},
                status=status.HTTP_403_FORBIDDEN
            )

        # Получаем корзину текущего пользователя
        basket = Order.objects.filter(
            user=request.user,
            state='basket'
        ).first()

        if basket is None:
            return Response({
                'id': None,
                'state': 'basket',
                'ordered_items': [],
                'total_sum': 0
            })

        serializer = BasketSerializer(basket)
        return Response(serializer.data)

    @transaction.atomic
    def post(self, request):
        # Проверяем роль пользователя
        if request.user.type != 'buyer':
            return Response(
                {'error': 'Доступ разрешен только покупателям'},
                status=status.HTTP_403_FORBIDDEN
            )

        # Получаем список добавляемых товаров
        items = self.get_request_items(request)

        serializer = BasketAddItemSerializers(
            data=items,
            many=True,
            allow_empty=False
        )
        serializer.is_valid(raise_exception=True)

        # Получаем или создаем корзину покупателя
        basket, created = Order.objects.get_or_create(
            user=request.user,
            state='basket'
        )

        for item in serializer.validated_data:
            product_info = item['product_info']
            quantity = item['quantity']

            # Получаем или создаем позицию корзины
            order_item, created = OrderItem.objects.get_or_create(
                order=basket,
                product_info=product_info,
                defaults={'quantity': 0}
            )

            new_quantity = order_item.quantity + quantity

            # Проверяем достаточность остатка
            if new_quantity > product_info.quantity:
                raise ValidationError(
                    {'quantity': 'Недостаточно товара на складе'}
                )

            order_item.quantity = new_quantity
            order_item.save(update_fields=['quantity'])

        return Response(BasketSerializer(basket).data)


    def get_request_items(self, request):
        """Получение списка позиций из запроса"""

        items = request.data.get('items')

        if isinstance(items, str):
            try:
                items = json.loads(items)
            except json.JSONDecodeError:
                raise ValidationError(
                    {'items': 'Некорректный формат JSON'}
                )
        return items


    @transaction.atomic
    def put(self, request):
        # Проверяем роль пользователя
        if request.user.type != 'buyer':
            return Response(
                {'error': 'Доступ разрешен только покупателям'},
                status=status.HTTP_403_FORBIDDEN
            )

        items = self.get_request_items(request)

        serializer = BasketUpdateItemSerializers(
            data=items,
            many=True,
            allow_empty=False
        )
        serializer.is_valid(raise_exception=True)

        # Получаем корзину текущего покупателя
        basket = Order.objects.filter(
            user=request.user,
            state='basket'
        ).first()

        if basket is None:
            raise ValidationError(
                {'error': 'Корзина не найдена'}
            )

        for item in serializer.validated_data:
            # Ищем позицию только в корзине покупателя
            order_item = OrderItem.objects.filter(
                id=item['id'],
                order=basket
            ).first()

            if order_item is None:
                raise ValidationError(
                    {'id': 'Позиция не найдена'}
                )

            product_info = order_item.product_info

            # Проверяем доступность поставщика и остаток
            if not product_info.shop.state:
                raise ValidationError(
                    {'error': 'Магазин не принимает заказы'}
                )

            if item['quantity'] > product_info.quantity:
                raise ValidationError(
                    {'quantity': 'Недостаточно товара на складе'}
                )

            # Устанавливаем новое количество
            order_item.quantity = item['quantity']
            order_item.save(update_fields=['quantity'])

        return Response(BasketSerializer(basket).data)


    @transaction.atomic
    def delete(self, request):
        # Проверяем пароль пользователя
        if request.user.type != 'buyer':
            return Response(
                {'error': 'Доступ разрешен только покупателям'},
                status=status.HTTP_403_FORBIDDEN
            )

        items = request.data.get('items')

        # Преобразуем строку ID в список
        if isinstance(items, str):
            items = items.split(',')

        # Проверяем список идентификаторов
        field = serializers.ListField(
            child=serializers.IntegerField(min_value=1),
            allow_empty=False
        )
        item_ids = field.run_validation(items)

        # Получаем корзину покупателя
        basket = Order.objects.filter(
            user=request.user,
            state='basket'
        ).first()

        if basket is None:
            raise ValidationError(
                {'error': 'Корзина не найдена'}
            )

        # Получаем удаляемые позиции
        order_items = OrderItem.objects.filter(
            order=basket,
            id__in=item_ids
        )

        # Проверяем существование всех позиций
        if order_items.count() != len(set(item_ids)):
            raise ValidationError(
                {'items': 'Позиции не найдены'}
            )

        order_items.delete()
        return Response(BasketSerializer(basket).data)


class ContactView(APIView):
    """Управление контактами и адресами доставки"""
    permission_classes = [IsAuthenticated]

    def get(self, request):
        """Получение контактов текущего пользователя"""
        contacts = Contact.objects.filter(user=request.user)
        serializer = ContactSerializer(contacts, many=True)

        return Response(serializer.data)

    def post(self, request):
        """Создание нового контакта"""
        data = request.data.copy()

        # Используем данные пользователя, если получатель не указан
        data.setdefault('first_name', request.user.first_name)
        data.setdefault('last_name', request.user.last_name)
        data.setdefault('email', request.user.email)

        serializer = ContactSerializer(data=data)
        serializer.is_valid(raise_exception=True)
        serializer.save( user=request.user)

        return Response(
            serializer.data,
            status=status.HTTP_201_CREATED
        )

    def put(self, request):
        """Изменение существующего контакта"""
        contact = get_object_or_404(
            Contact,
            id=request.data.get('id'),
            user=request.user
        )

        serializer = ContactSerializer(
            contact,
            data=request.data,
            partial=True
        )

        serializer.is_valid(raise_exception=True)
        serializer.save()

        return Response(serializer.data)

    def delete(self, request):
        """Удаление контактов текущего пользователя"""
        items = request.data.get('items', '')

        try:
            contact_ids = {int(item) for item in items.split(',')}
        except (ValueError, AttributeError):
            return Response(
                {'error': 'Некорректный список ID контактов'},
                status=status.HTTP_400_BAD_REQUEST
            )

        contacts = Contact.objects.filter(
            user=request.user,
            id__in=contact_ids
        )

        if contacts.count() != len(contact_ids):
            return Response(
                {'error': 'Один или несколько контактов не найдены'},
                status=status.HTTP_400_BAD_REQUEST
            )

        contacts.delete()

        return Response(status=status.HTTP_204_NO_CONTENT)


