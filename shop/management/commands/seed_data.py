import os
from django.core.management.base import BaseCommand
from django.contrib.auth.models import User
from django.core.files.base import ContentFile
from shop.models import Category, Product, Banner

class Command(BaseCommand):
    help = 'Seeds initial database records, products, categories, and an admin user for demonstration purposes'

    def handle(self, *args, **options):
        self.stdout.write("Seeding initial database records...")

        # 1. Create Superuser if not exists
        if not User.objects.filter(username='admin').exists():
            User.objects.create_superuser('admin', 'admin@example.com', 'adminpassword')
            self.stdout.write(self.style.SUCCESS("Superuser created successfully! Username: admin, Password: adminpassword"))
        else:
            self.stdout.write("Superuser 'admin' already exists.")

        # 2. Create Categories
        cats = [
            {'name_uz': 'Noutbuklar', 'name_ru': 'Ноутбуки'},
            {'name_uz': 'Kompyuter qismlari', 'name_ru': 'Комплектующие'},
            {'name_uz': 'Aksessuarlar', 'name_ru': 'Аксессуары'}
        ]
        category_objects = {}
        for c in cats:
            obj, created = Category.objects.get_or_create(
                name_uz=c['name_uz'],
                defaults={'name_ru': c['name_ru']}
            )
            category_objects[c['name_uz']] = obj
            if created:
                self.stdout.write(f"Category '{c['name_uz']}' created.")

        # Create a simple transparent 1x1 pixel image content for placeholder image fields
        # This allows products and banners to have valid images without failing model requirements
        pixel_image_data = (
            b'\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x06\x00\x00\x00\x1f\x15\xc4\x89'
            b'\x00\x00\x00\rIDATx\x9cc`0\x00\x00\x00\x02\x00\x01H\xaf\xa4q\x00\x00\x00\x00IEND\xaeB`\x82'
        )

        # 3. Create Banner
        if not Banner.objects.exists():
            banner = Banner(title="Yozgi Chegirmalar! SmartBook Pro Laptoplari")
            banner.image.save('banner1.png', ContentFile(pixel_image_data), save=False)
            banner.is_active = True
            banner.save()
            self.stdout.write(self.style.SUCCESS("Default Banner created."))

        # 4. Create Products
        products_data = [
            {
                'category': category_objects['Noutbuklar'],
                'name_uz': 'SmartBook Pro Max Gaming',
                'name_ru': 'SmartBook Pro Max Игровой',
                'price': 14500000.00,
                'image_name': 'laptop1.png',
                'desc_uz': 'Intel Core i9 13-avlod, RTX 4070 GPU, 32GB RAM, 1TB SSD. O\'yinlar va render uchun mukammal noutbuk.',
                'desc_ru': 'Intel Core i9 13-го поколения, GPU RTX 4070, 32 ГБ ОЗУ, 1 ТБ SSD. Отличный ноутбук для игр и рендеринга.',
                'is_sale': True
            },
            {
                'category': category_objects['Noutbuklar'],
                'name_uz': 'Lenovo Legion 5 Slim',
                'name_ru': 'Lenovo Legion 5 Slim',
                'price': 12800000.00,
                'image_name': 'laptop2.png',
                'desc_uz': 'AMD Ryzen 7, RTX 4060, 16GB RAM, 512GB SSD. Yupqa va yengil dizayndagi kuchli o\'yin noutbuki.',
                'desc_ru': 'AMD Ryzen 7, RTX 4060, 16 ГБ ОЗУ, 512 ГБ SSD. Мощный игровой ноутбук в тонком и легком дизайне.',
                'is_sale': False
            },
            {
                'category': category_objects['Kompyuter qismlari'],
                'name_uz': 'Nvidia GeForce RTX 4090 Rog Strix',
                'name_ru': 'Nvidia GeForce RTX 4090 Rog Strix',
                'price': 28500000.00,
                'image_name': 'gpu.png',
                'desc_uz': '24GB GDDR6X xotira, eng so\'nggi avlod ray tracing yadrolari, yuqori darajadagi sovutish tizimi.',
                'desc_ru': '24 ГБ памяти GDDR6X, ядра трассировки лучей последнего поколения, передовая система охлаждения.',
                'is_sale': True
            },
            {
                'category': category_objects['Aksessuarlar'],
                'name_uz': 'HyperX QuadCast S Mikrofoni',
                'name_ru': 'Микрофон HyperX QuadCast S',
                'price': 2100000.00,
                'image_name': 'mic.png',
                'desc_uz': 'RGB yoritgichli professional strimer mikrofoni. Ovozni tiniq yozadi va shovqinlarni filtrlaydi.',
                'desc_ru': 'Профессиональный стримерский микрофон с RGB-подсветкой. Записывает чистый звук и фильтрует шумы.',
                'is_sale': False
            }
        ]

        for p in products_data:
            if not Product.objects.filter(name_uz=p['name_uz']).exists():
                prod = Product(
                    category=p['category'],
                    name_uz=p['name_uz'],
                    name_ru=p['name_ru'],
                    price=p['price'],
                    description_uz=p['desc_uz'],
                    description_ru=p['desc_ru'],
                    is_sale=p['is_sale']
                )
                prod.image.save(p['image_name'], ContentFile(pixel_image_data), save=False)
                prod.save()
                self.stdout.write(f"Product '{p['name_uz']}' created.")

        self.stdout.write(self.style.SUCCESS("Database seeding completed successfully!"))
