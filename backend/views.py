import json
from dataclasses import field

from django.core.mail import send_mail
from django.db import transaction
from django.db.models import Q, F, Prefetch
from django.utils import timezone
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.authtoken.models import Token
from rest_framework.exceptions import ValidationError
from rest_framework.generics import get_object_or_404
from rest_framework import status
from rest_framework import serializers
from .notifications import send_order_notifications
from .models import (
    ConfirmEmailToken,
    Shop,
    Category,
    ProductInfo,
    Order,
    OrderItem,
    Contact, Product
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
    ContactSerializer,
    OrderCreateSerializer,
    OrderHistorySerializer,
    OrderStatusSerializer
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


class OrderView(APIView):
    """Оформление и просмотр заказов покупателя"""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        # История заказов доступна покупателям
        if request.user.type != 'buyer':
            return Response(
                {'detail': 'Доступ разрешён только покупателям'},
                status=status.HTTP_403_FORBIDDEN
            )

        # Получаем оформленные заказы текущего покупателя
        orders = Order.objects.filter(
            user=request.user
        ).exclude(
            state='basket'
        ).prefetch_related(
            Prefetch(
                'ordered_items',
                queryset=OrderItem.objects.select_related(
                    'product_info__product',
                    'product_info__shop'
                )
            )
        ).order_by('-placed_at', '-id')

        # Получаем ID конкретного заказа из параметров запроса
        order_id = request.query_params.get('id')

        if order_id is not None:
            try:
                order_id = int(order_id)

                if order_id <= 0:
                    raise ValueError

            except ValueError:
                raise ValidationError(
                    'ID заказа должен быть положительным целым числом'
                )

            order = get_object_or_404(orders, id=order_id)
            serializer = OrderHistorySerializer(order)

            return Response(serializer.data)

        serializer = OrderHistorySerializer(orders, many=True)

        return Response(serializer.data)

    @transaction.atomic
    def post(self, request):
        # Оформлять заказы могут только покупатели
        if request.user.type != 'buyer':
            return Response(
                {'detail': 'Доступ разрешен только покупателям'},
                status=status.HTTP_403_FORBIDDEN
            )

        serializer = OrderCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        # Получаем корзину текущего покупателя
        order = get_object_or_404(
            Order,
            id=serializer.validated_data['id'],
            user=request.user,
            state = 'basket'
        )

        # Получаем контакт текущего покупателя
        contact = get_object_or_404(
            Contact,
            id=serializer.validated_data['contact'],
            user = request.user
        )

        # Проверяем наличие товаров в корзине
        if not order.ordered_items.exists():
            return Response(
                {'detail': 'Корзина пуста'},
                status=status.HTTP_400_BAD_REQUEST
            )

        # Получаем позиции корзины вместе с предложениями и магазинами
        items = list(
            order.ordered_items.select_related(
                'product_info__shop'
            )
        )

        items = list(
            order.ordered_items.select_related(
                'product_info__shop',
                'product_info__product'
            )
        )


        # Проверяем доступность поставщиков и остатки товаров
        for item in items:
            product_info = item.product_info

            if not product_info.shop.state:
                return Response(
                    {'detail': 'Магазин не принимает заказы'},
                    status=status.HTTP_400_BAD_REQUEST
                )

            if item.quantity > product_info.quantity:
                return Response(
                    {'detail': 'Недостаточно товара на складе'},
                    status=status.HTTP_400_BAD_REQUEST
                )

        # Фиксируем цены товаров на момент оформления
        for item in items:
            item.price = item.product_info.price

        # Сохраняем контактные данные и дату оформления
        order.contact = contact
        order.contact_snapshot = dict(ContactSerializer(contact).data)
        order.placed_at = timezone.now()

        # Переводим корзину в новый заказ
        order.state = 'new'

        updated = Order.objects.filter(
            id=order.id,
            user=request.user,
            state = 'basket'
        ).update(
            state=order.state,
            contact=contact,
            contact_snapshot=order.contact_snapshot,
            placed_at=order.placed_at
        )

        if not updated:
            raise ValidationError('Корзина уже оформлена')

        # Списываем остатки и сохраняем цены товаров
        for item in items:
            updated = ProductInfo.objects.filter(
                id=item.product_info_id,
                quantity__gte=item.quantity,
                shop__state=True
            ).update(
                quantity=F('quantity') - item.quantity
            )

            if not updated:
                raise ValidationError(
                    'Товар недоступен или недостаточно остатков'
                )

            item.save(update_fields=['price'])

        # Отправляем письма только после успешной транзакции
        transaction.on_commit(
            lambda: send_order_notifications(order, items),
            robust=True
        )

        return Response(
            {'id': order.id, 'state': order.state},
            status=status.HTTP_200_OK
        )

    def patch(self, request):
        # Изменять статус может только администратор
        if not request.user.is_staff:
            return Response(
                {'detail': 'Доступ разрешён только администратору'},
                status=status.HTTP_403_FORBIDDEN
            )

        serializer = OrderStatusSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        order = get_object_or_404(
            Order.objects.exclude(state='basket'),
            id=serializer.validated_data['id']
        )

        # Допустимые переходы между статусами
        transitions = {
            'new': 'confirmed',
            'confirmed': 'assembled',
            'assembled': 'sent',
            'sent': 'delivered'
        }

        new_state = serializer.validated_data['state']

        if transitions.get(order.state) != new_state:
            raise ValidationError(
                'Недопустимый переход между статусами'
            )

        updated = Order.objects.filter(
            id=order.id,
            state=order.state
        ).update(state=new_state)

        if not updated:
            raise ValidationError('Статус заказа уже изменился')

        return Response(
            {'id': order.id, 'state': new_state}
        )


