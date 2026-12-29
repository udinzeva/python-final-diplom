from django.conf import settings
from django.core.mail import send_mail, mail_admins


def send_order_notifications(order, items):
    """Отправка уведомлений об оформленном заказе"""

    # Формируем список товаров и итоговую стоимость
    lines = []
    total = 0

    for item in items:
        product_info = item.product_info
        subtotal = item.price * item.quantity
        total += subtotal

        lines.append(
            f'{product_info.product.name} '
            f'({product_info.shop.name}) — '
            f'{item.quantity} шт. × {item.price} руб. '
            f'= {subtotal} руб.'
        )

    order_details = (
        f'Заказ №{order.id}\n\n'
        + '\n'.join(lines)
        + f'\n\nИтого: {total:.2f} руб.'
    )

    # Отправляем подтверждение покупателю
    send_mail(
        subject=f'Подтверждение заказа №{order.id}',
        message=order_details,
        from_email=settings.DEFAULT_FROM_EMAIL,
        recipient_list=[order.user.email]
    )

    # Формируем контактные данные для накладной
    contact_details = '\n'.join(
        f'{key}: {value}'
        for key, value in order.contact_snapshot.items()
        if key != 'id' and value
    )

    # Отправляем накладную администратору
    mail_admins(
        subject=f'Накладная по заказу №{order.id}',
        message=(
            order_details
            + '\n\nКонтактные данные:\n'
            + contact_details
        )
    )