from decimal import Decimal

from django.test import TestCase

from brands.models import Brand
from categories.models import Category
from products.models import Product
from suppliers.models import Supplier

from .models import Inflow


class InflowSignalTests(TestCase):

    def setUp(self):
        self.product = Product.objects.create(
            title='Notebook Pro',
            category=Category.objects.create(name='Informática'),
            brand=Brand.objects.create(name='Acme'),
            cost_price=Decimal('100.00'),
            selling_price=Decimal('150.00'),
            quantity=10,
        )
        self.supplier = Supplier.objects.create(name='Distribuidora XYZ')

    def test_valid_inflow_adds_quantity_via_signal(self):
        Inflow.objects.create(supplier=self.supplier, product=self.product, quantity=5)

        self.product.refresh_from_db()
        self.assertEqual(self.product.quantity, 15)

    def test_editing_inflow_does_not_reprocess_signal(self):
        inflow = Inflow.objects.create(supplier=self.supplier, product=self.product, quantity=5)

        inflow.quantity = 50
        inflow.description = 'Quantidade corrigida'
        inflow.save()

        self.product.refresh_from_db()
        self.assertEqual(self.product.quantity, 15)
