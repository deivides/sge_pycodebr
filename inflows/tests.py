from decimal import Decimal

from django.core.cache import cache
from django.test import TestCase
from django.urls import reverse
from rest_framework.test import APIClient

from app.testing import create_user, jwt_client
from brands.models import Brand
from categories.models import Category
from products.models import Product
from suppliers.models import Supplier

from .forms import InflowForm
from .models import Inflow


def make_product(title='Notebook Pro', quantity=10):
    return Product.objects.create(
        title=title,
        category=Category.objects.create(name=f'Categoria {title}'),
        brand=Brand.objects.create(name=f'Marca {title}'),
        cost_price=Decimal('100.00'),
        selling_price=Decimal('150.00'),
        quantity=quantity,
    )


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


class InflowAPITests(TestCase):

    def setUp(self):
        cache.clear()
        self.product = make_product(quantity=10)
        self.supplier = Supplier.objects.create(name='Distribuidora XYZ')
        self.inflow = Inflow.objects.create(supplier=self.supplier, product=self.product, quantity=2)
        self.product.refresh_from_db()  # 12 after the signal
        create_user('operador', 'inflows.view_inflow', 'inflows.add_inflow')
        self.client = jwt_client('operador')
        self.list_url = reverse('inflow-create-list-api-view')
        self.detail_url = reverse('inflow-detail-api-view', args=[self.inflow.pk])

    def test_list(self):
        response = self.client.get(self.list_url)

        self.assertEqual(response.status_code, 200)
        self.assertEqual([item['id'] for item in response.data['results']], [self.inflow.pk])

    def test_create_increases_product_quantity(self):
        response = self.client.post(
            self.list_url,
            {'supplier': self.supplier.pk, 'product': self.product.pk, 'quantity': 5},
            format='json',
        )

        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(Inflow.objects.count(), 2)
        self.product.refresh_from_db()
        self.assertEqual(self.product.quantity, 17)

    def test_create_missing_required_fields_returns_400(self):
        response = self.client.post(self.list_url, {'description': 'Incompleta'}, format='json')

        self.assertEqual(response.status_code, 400)
        for field in ('supplier', 'product', 'quantity'):
            self.assertIn(field, response.data)
        self.assertEqual(Inflow.objects.count(), 1)
        self.product.refresh_from_db()
        self.assertEqual(self.product.quantity, 12)

    def test_retrieve(self):
        response = self.client.get(self.detail_url)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['quantity'], 2)
        self.assertEqual(response.data['product'], self.product.pk)


class InflowAPIAuthTests(TestCase):

    def setUp(self):
        cache.clear()
        self.product = make_product()
        self.supplier = Supplier.objects.create(name='Distribuidora XYZ')
        self.inflow = Inflow.objects.create(supplier=self.supplier, product=self.product, quantity=2)
        self.list_url = reverse('inflow-create-list-api-view')
        self.detail_url = reverse('inflow-detail-api-view', args=[self.inflow.pk])
        self.payload = {'supplier': self.supplier.pk, 'product': self.product.pk, 'quantity': 5}

    def test_requests_without_token_return_401(self):
        client = APIClient()
        self.assertEqual(client.get(self.list_url).status_code, 401)
        self.assertEqual(client.get(self.detail_url).status_code, 401)
        self.assertEqual(client.post(self.list_url, self.payload, format='json').status_code, 401)

    def test_user_without_view_permission_gets_403(self):
        create_user('sem_perfil')
        client = jwt_client('sem_perfil')

        self.assertEqual(client.get(self.list_url).status_code, 403)
        self.assertEqual(client.get(self.detail_url).status_code, 403)

    def test_reader_cannot_create(self):
        create_user('leitor', 'inflows.view_inflow')
        client = jwt_client('leitor')

        response = client.post(self.list_url, self.payload, format='json')

        self.assertEqual(response.status_code, 403)
        self.assertEqual(Inflow.objects.count(), 1)
        self.product.refresh_from_db()
        self.assertEqual(self.product.quantity, 12)


class InflowFormTests(TestCase):

    def setUp(self):
        self.product = make_product()
        self.supplier = Supplier.objects.create(name='Distribuidora XYZ')

    def test_valid_form(self):
        form = InflowForm(data={'supplier': self.supplier.pk, 'product': self.product.pk, 'quantity': 3})

        self.assertTrue(form.is_valid(), form.errors)
        form.save()
        self.product.refresh_from_db()
        self.assertEqual(self.product.quantity, 13)

    def test_missing_required_fields(self):
        form = InflowForm(data={'description': 'Sem dados'})

        self.assertFalse(form.is_valid())
        for field in ('supplier', 'product', 'quantity'):
            self.assertEqual(form.errors[field], ['Este campo é obrigatório.'])

    def test_non_numeric_quantity(self):
        form = InflowForm(data={'supplier': self.supplier.pk, 'product': self.product.pk, 'quantity': 'dez'})

        self.assertFalse(form.is_valid())
        self.assertEqual(form.errors['quantity'], ['Informe um número inteiro.'])


class InflowListFilterTests(TestCase):

    def setUp(self):
        supplier = Supplier.objects.create(name='Distribuidora XYZ')
        Inflow.objects.create(supplier=supplier, product=make_product('Notebook Pro'), quantity=1)
        Inflow.objects.create(supplier=supplier, product=make_product('Teclado Mecânico'), quantity=1)
        self.client.force_login(create_user('leitor', 'inflows.view_inflow'))

    def test_filter_by_product_title_icontains(self):
        response = self.client.get(reverse('inflow_list'), {'product': 'notebook'})

        self.assertEqual(response.status_code, 200)
        titles = [inflow.product.title for inflow in response.context['inflows']]
        self.assertEqual(titles, ['Notebook Pro'])
        self.assertContains(response, 'Notebook Pro')
        self.assertNotContains(response, 'Teclado Mecânico')

    def test_without_filter_lists_all(self):
        response = self.client.get(reverse('inflow_list'))

        titles = sorted(inflow.product.title for inflow in response.context['inflows'])
        self.assertEqual(titles, ['Notebook Pro', 'Teclado Mecânico'])
