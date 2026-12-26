import yaml

from .models import Shop, Category, Product, ProductInfo, Parameter, ProductParameter


def import_price(file_path, user):
    """Импорт прайс-листа поставщика из YAML"""

    # Читаем содержимое прайс-листа
    with open(file_path, encoding='utf-8') as file:
        data = yaml.safe_load(file)

    # Создаем или обновляем магазин поставщика
    shop, created = Shop.objects.update_or_create(
        user=user,
        defaults={'name': data['shop']}
    )

    # Создаем категории и связываем их с магазином
    category_map = {}

    for item in data['categories']:
        category, created = Category.objects.get_or_create(
            name=item['name']
        )

        category.shops.add(shop)

        category_map[item['id']] = category

    # Создаем товары и предложения поставщика
    for item in data['goods']:
        product, created = Product.objects.get_or_create(
            name=item['name'],
            category=category_map[item['category']]
        )

        product_info, created = ProductInfo.objects.update_or_create(
            shop=shop,
            external_id=item['id'],
            defaults={
                'product': product,
                'model': item['model'],
                'price': item['price'],
                'price_rrc': item['price_rrc'],
                'quantity': item['quantity']
            }
        )

        # Создаем и обновляем характеристики товара
        for name, value in item['parameters'].items():
            parameter, created = Parameter.objects.get_or_create(
                name=name
            )

            ProductParameter.objects.update_or_create(
                product_info=product_info,
                parameter=parameter,
                defaults={'value': str(value)}
            )

    return shop