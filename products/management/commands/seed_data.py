import random
from datetime import timedelta
from decimal import Decimal

from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from brands.models import Brand
from categories.models import Category
from inflows.models import Inflow
from outflows.models import Outflow
from products.models import Product
from suppliers.models import Supplier


BRANDS = [
    ('Samsung', 'Eletrônicos, smartphones e eletrodomésticos.'),
    ('Apple', 'Smartphones, computadores e acessórios.'),
    ('Dell', 'Notebooks, desktops e monitores.'),
    ('Logitech', 'Periféricos de informática.'),
    ('LG', 'TVs, monitores e eletrodomésticos.'),
    ('JBL', 'Caixas de som e fones de ouvido.'),
    ('Intelbras', 'Redes, segurança e telefonia.'),
    ('Multilaser', 'Eletrônicos e acessórios em geral.'),
]

CATEGORIES = [
    ('Smartphones', 'Celulares e smartphones.'),
    ('Notebooks', 'Computadores portáteis.'),
    ('Monitores', 'Monitores para computador.'),
    ('Periféricos', 'Mouses, teclados, webcams e similares.'),
    ('Áudio', 'Fones de ouvido e caixas de som.'),
    ('Redes', 'Roteadores, switches e acessórios de rede.'),
    ('Televisores', 'Smart TVs e televisores.'),
]

SUPPLIERS = [
    ('Distribuidora TechBrasil Ltda.', 'Distribuidor nacional de eletrônicos. São Paulo/SP.'),
    ('Ingram Micro Brasil', 'Distribuidor de tecnologia e informática.'),
    ('Aldo Componentes Eletrônicos', 'Atacadista de eletrônicos. Maringá/PR.'),
    ('Allied Tecnologia S.A.', 'Distribuição de smartphones e acessórios.'),
    ('Oderço Distribuidora', 'Informática e eletrônicos. Maringá/PR.'),
]

# (title, category, brand, serie_number, cost_price, selling_price, description)
PRODUCTS = [
    ('Galaxy S24 128GB', 'Smartphones', 'Samsung', 'SM-S921B', '3200.00', '4499.00', 'Smartphone Samsung Galaxy S24, 8GB RAM.'),
    ('Galaxy A55 256GB', 'Smartphones', 'Samsung', 'SM-A556E', '1550.00', '2299.00', 'Smartphone Samsung Galaxy A55, 8GB RAM.'),
    ('iPhone 15 128GB', 'Smartphones', 'Apple', 'MTP03BR/A', '4300.00', '5999.00', 'Apple iPhone 15, tela de 6,1".'),
    ('MacBook Air M3 13"', 'Notebooks', 'Apple', 'MRXN3BZ/A', '7800.00', '10499.00', 'MacBook Air com chip M3, 8GB RAM, 256GB SSD.'),
    ('Inspiron 15 3520 i5', 'Notebooks', 'Dell', 'I15-I1300-A40P', '2700.00', '3799.00', 'Notebook Dell Inspiron, Core i5, 8GB RAM, 512GB SSD.'),
    ('Monitor Dell P2422H 24"', 'Monitores', 'Dell', 'P2422H', '850.00', '1299.00', 'Monitor Full HD IPS de 24 polegadas.'),
    ('Monitor LG UltraGear 27" 144Hz', 'Monitores', 'LG', '27GN65R', '1050.00', '1599.00', 'Monitor gamer Full HD IPS, 144Hz.'),
    ('Mouse Logitech MX Master 3S', 'Periféricos', 'Logitech', '910-006561', '420.00', '649.00', 'Mouse sem fio ergonômico.'),
    ('Teclado Logitech K380', 'Periféricos', 'Logitech', '920-009589', '140.00', '229.00', 'Teclado Bluetooth multidispositivo.'),
    ('Webcam Logitech C920', 'Periféricos', 'Logitech', '960-001055', '280.00', '429.00', 'Webcam Full HD 1080p.'),
    ('Mouse Multilaser MO277', 'Periféricos', 'Multilaser', 'MO277', '18.00', '39.90', 'Mouse sem fio básico.'),
    ('Fone JBL Tune 520BT', 'Áudio', 'JBL', 'JBLT520BTBLK', '190.00', '299.00', 'Fone de ouvido Bluetooth on-ear.'),
    ('Caixa de Som JBL Flip 6', 'Áudio', 'JBL', 'JBLFLIP6BLK', '520.00', '799.00', 'Caixa de som portátil à prova d\'água.'),
    ('Galaxy Buds FE', 'Áudio', 'Samsung', 'SM-R400N', '330.00', '499.00', 'Fone sem fio com cancelamento de ruído.'),
    ('Roteador Intelbras Twibi Giga', 'Redes', 'Intelbras', '4750081', '310.00', '479.00', 'Roteador mesh Wi-Fi 5 gigabit.'),
    ('Switch Intelbras SG 800 Q+', 'Redes', 'Intelbras', '4760045', '150.00', '239.00', 'Switch 8 portas gigabit.'),
    ('Smart TV LG 55" 4K', 'Televisores', 'LG', '55UR8750PSA', '2300.00', '3199.00', 'Smart TV LG UHD 4K com ThinQ AI.'),
    ('Smart TV Samsung 50" Crystal UHD', 'Televisores', 'Samsung', 'UN50CU7700', '1900.00', '2699.00', 'Smart TV Samsung 4K Crystal UHD.'),
]

# Initial purchase size per product (title -> quantity). Low values leave a few
# products with low/zero stock so the dashboard and AI insights have something to flag.
INITIAL_STOCK = {
    'Galaxy S24 128GB': 25,
    'Galaxy A55 256GB': 40,
    'iPhone 15 128GB': 20,
    'MacBook Air M3 13"': 4,
    'Inspiron 15 3520 i5': 15,
    'Monitor Dell P2422H 24"': 20,
    'Monitor LG UltraGear 27" 144Hz': 18,
    'Mouse Logitech MX Master 3S': 30,
    'Teclado Logitech K380': 35,
    'Webcam Logitech C920': 6,
    'Mouse Multilaser MO277': 120,
    'Fone JBL Tune 520BT': 45,
    'Caixa de Som JBL Flip 6': 25,
    'Galaxy Buds FE': 30,
    'Roteador Intelbras Twibi Giga': 20,
    'Switch Intelbras SG 800 Q+': 25,
    'Smart TV LG 55" 4K': 8,
    'Smart TV Samsung 50" Crystal UHD': 10,
}

# Products restocked mid-period (title -> quantity).
RESTOCKS = {
    'Galaxy A55 256GB': 20,
    'Mouse Multilaser MO277': 60,
    'Fone JBL Tune 520BT': 25,
    'Mouse Logitech MX Master 3S': 15,
}

DAYS = 30


class Command(BaseCommand):
    help = 'Insere dados de exemplo: marcas, categorias, fornecedores e produtos (idempotente).'

    @transaction.atomic
    def handle(self, *args, **options):
        counts = {}

        brands = {}
        created = 0
        for name, description in BRANDS:
            obj, was_created = Brand.objects.get_or_create(name=name, defaults={'description': description})
            brands[name] = obj
            created += was_created
        counts['Marcas'] = created

        categories = {}
        created = 0
        for name, description in CATEGORIES:
            obj, was_created = Category.objects.get_or_create(name=name, defaults={'description': description})
            categories[name] = obj
            created += was_created
        counts['Categorias'] = created

        created = 0
        for name, description in SUPPLIERS:
            _, was_created = Supplier.objects.get_or_create(name=name, defaults={'description': description})
            created += was_created
        counts['Fornecedores'] = created

        created = 0
        for title, category, brand, serie, cost, price, description in PRODUCTS:
            # quantity stays 0: stock is driven by inflow/outflow signals.
            _, was_created = Product.objects.get_or_create(
                title=title,
                defaults={
                    'category': categories[category],
                    'brand': brands[brand],
                    'serie_number': serie,
                    'cost_price': Decimal(cost),
                    'selling_price': Decimal(price),
                    'description': description,
                },
            )
            created += was_created
        counts['Produtos'] = created

        seeded = Product.objects.filter(title__in=INITIAL_STOCK)
        if Inflow.objects.filter(product__in=seeded).exists() or Outflow.objects.filter(product__in=seeded).exists():
            self.stdout.write('Produtos de exemplo já têm movimentações; entradas/saídas não foram inseridas.')
        else:
            counts['Entradas'], counts['Saídas'] = self._seed_movements(Supplier.objects.all())

        for label, n in counts.items():
            self.stdout.write(f'{label}: {n} criado(s)')
        self.stdout.write(self.style.SUCCESS('Dados de exemplo inseridos.'))

    def _seed_movements(self, suppliers):
        """Create inflows/outflows over the last DAYS days.

        Records are created through the ORM so the post_save signals update
        Product.quantity; created_at is backdated afterwards with a queryset
        update(), which does not fire signals.
        """
        rng = random.Random(42)
        now = timezone.now()
        suppliers = list(suppliers)
        products = {p.title: p for p in Product.objects.filter(title__in=INITIAL_STOCK)}

        def at(days_ago):
            return (now - timedelta(days=days_ago)).replace(
                hour=rng.randint(8, 18), minute=rng.randint(0, 59), second=0, microsecond=0,
            )

        # (timestamp, kind, product title, quantity)
        events = []
        for title, qty in INITIAL_STOCK.items():
            events.append((at(DAYS), 'in', title, qty))
        for title, qty in RESTOCKS.items():
            events.append((at(rng.randint(10, 14)), 'in', title, qty))
        for days_ago in range(DAYS - 1, -1, -1):
            for _ in range(rng.randint(2, 6)):
                events.append((at(days_ago), 'out', rng.choice(list(INITIAL_STOCK)), rng.randint(1, 3)))
        events.sort(key=lambda e: e[0])

        stock = {title: 0 for title in INITIAL_STOCK}
        n_in = n_out = 0
        for when, kind, title, qty in events:
            product = products[title]
            if kind == 'in':
                obj = Inflow.objects.create(
                    supplier=rng.choice(suppliers), product=product, quantity=qty,
                    description='Compra de reposição de estoque.',
                )
                stock[title] += qty
                n_in += 1
                model = Inflow
            else:
                qty = min(qty, stock[title])
                if qty <= 0:
                    continue
                obj = Outflow.objects.create(product=product, quantity=qty, description='Venda no balcão.')
                stock[title] -= qty
                n_out += 1
                model = Outflow
            product.refresh_from_db()
            model.objects.filter(pk=obj.pk).update(created_at=when, updated_at=when)

        return n_in, n_out
