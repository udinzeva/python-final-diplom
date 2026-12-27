from secrets import token_bytes

from django.shortcuts import render

from django.core.mail import send_mail
from django.db import transaction
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.permissions import AllowAny
from rest_framework.authtoken.models import Token
from rest_framework import status
from .models import ConfirmEmailToken
from .serializers import RegisterSerializer, ConfirmEmailSerializer, LoginSerializer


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
