from django.conf import settings
from django.core.mail import send_mail
from django.dispatch import receiver
from django_rest_passwordreset.signals import reset_password_token_created
from rest_framework.authtoken.models import Token
from django_rest_passwordreset.signals import post_password_reset


@receiver(reset_password_token_created)
def send_password_reset_email(sender, reset_password_token, **kwargs):
    """Отправка письма с токеном восстановления пароля"""

    send_mail(
        subject='восстановление пароля',
        message=f'Ваш токен восстановления: {reset_password_token.key}',
        from_email=settings.DEFAULT_FROM_EMAIL,
        recipient_list=[reset_password_token.user.email],
    )

@receiver(post_password_reset)
def delete_auth_token(sender, user, **kwargs):
    """Удаление токена аутентификации после смены пароля"""

    Token.objects.filter(user=user).delete()