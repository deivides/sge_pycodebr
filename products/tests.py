from decimal import Decimal

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse
from rest_framework.test import APIClient

from app.testing import create_user, jwt_client
from brands.models import Brand
from categories.models import Category

from .forms import ProductForm
from .models import Product


class ProductFixtureMixin:

    def setUp(self):
        self.category = Category.objects.create(name='Informática')
        self.brand = Brand.objects.create(name='Acme')
        self.product = Product.objects.create(
            title='Notebook Pro',
            category=self.category,
            brand=self.brand,
            serie_number='NB-001',
            cost_price=Decimal('100.00'),
            selling_price=Decimal('150.00'),
            quantity=10,
        )

    def payload(self, **overrides):
        data = {
            'title': 'Mouse Sem Fio',
            'category': self.category.pk,
            'brand': self.brand.pk,
            'description': '',
            'serie_number': 'MS-001',
            'cost_price': '20.00',
            'selling_price': '35.00',
        }
        data.update(overrides)
        return data


class ProductAPITests(ProductFixtureMixin, TestCase):

    def setUp(self):
        super().setUp()
        create_user(
            'gestor',
            'products.view_product', 'products.add_product',
            'products.change_product', 'products.delete_product',
        )
        self.client = jwt_client('gestor')
        self.list_url = reverse('products-create-list-api-view')
        self.detail_url = reverse('products-detail-api-view', args=[self.product.pk])

    def test_list(self):
        response = self.client.get(self.list_url)

        self.assertEqual(response.status_code, 200)
        self.assertEqual([item['title'] for item in response.data['results']], ['Notebook Pro'])

    def test_create(self):
        response = self.client.post(self.list_url, self.payload(), format='json')

        self.assertEqual(response.status_code, 201, response.data)
        product = Product.objects.get(title='Mouse Sem Fio')
        self.assertEqual(product.category, self.category)
        self.assertEqual(product.brand, self.brand)
        self.assertEqual(product.selling_price, Decimal('35.00'))

    def test_create_missing_required_fields_returns_400(self):
        response = self.client.post(self.list_url, {'title': 'Incompleto'}, format='json')

        self.assertEqual(response.status_code, 400)
        for field in ('category', 'brand', 'cost_price', 'selling_price'):
            self.assertIn(field, response.data)
        self.assertFalse(Product.objects.filter(title='Incompleto').exists())

    def test_create_with_nonexistent_brand_returns_400(self):
        response = self.client.post(self.list_url, self.payload(brand=9999), format='json')

        self.assertEqual(response.status_code, 400)
        self.assertIn('brand', response.data)

    def test_retrieve(self):
        response = self.client.get(self.detail_url)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['title'], 'Notebook Pro')
        self.assertEqual(response.data['quantity'], 10)

    def test_update(self):
        response = self.client.put(
            self.detail_url, self.payload(title='Notebook Pro 2', selling_price='199.90'), format='json'
        )

        self.assertEqual(response.status_code, 200, response.data)
        self.product.refresh_from_db()
        self.assertEqual(self.product.title, 'Notebook Pro 2')
        self.assertEqual(self.product.selling_price, Decimal('199.90'))

    def test_partial_update(self):
        response = self.client.patch(self.detail_url, {'description': 'Parcial'}, format='json')

        self.assertEqual(response.status_code, 200, response.data)
        self.product.refresh_from_db()
        self.assertEqual(self.product.description, 'Parcial')

    def test_delete(self):
        response = self.client.delete(self.detail_url)

        self.assertEqual(response.status_code, 204)
        self.assertFalse(Product.objects.filter(pk=self.product.pk).exists())


class ProductAPIAuthTests(ProductFixtureMixin, TestCase):

    def setUp(self):
        super().setUp()
        self.list_url = reverse('products-create-list-api-view')
        self.detail_url = reverse('products-detail-api-view', args=[self.product.pk])

    def test_requests_without_token_return_401(self):
        client = APIClient()
        self.assertEqual(client.get(self.list_url).status_code, 401)
        self.assertEqual(client.post(self.list_url, self.payload(), format='json').status_code, 401)
        self.assertEqual(client.delete(self.detail_url).status_code, 401)

    def test_user_without_view_permission_gets_403(self):
        create_user('sem_perfil')
        client = jwt_client('sem_perfil')

        self.assertEqual(client.get(self.list_url).status_code, 403)
        self.assertEqual(client.get(self.detail_url).status_code, 403)

    def test_reader_cannot_write(self):
        create_user('leitor', 'products.view_product')
        client = jwt_client('leitor')

        self.assertEqual(client.get(self.list_url).status_code, 200)
        self.assertEqual(client.post(self.list_url, self.payload(), format='json').status_code, 403)
        self.assertEqual(client.patch(self.detail_url, {'title': 'X'}, format='json').status_code, 403)
        self.assertEqual(client.delete(self.detail_url).status_code, 403)
        self.assertTrue(Product.objects.filter(pk=self.product.pk, title='Notebook Pro').exists())


class ProductFormTests(ProductFixtureMixin, TestCase):

    def test_valid_form(self):
        form = ProductForm(data=self.payload())

        self.assertTrue(form.is_valid(), form.errors)
        product = form.save()
        self.assertEqual(product.title, 'Mouse Sem Fio')
        self.assertEqual(product.quantity, 0)

    def test_quantity_is_not_editable_through_form(self):
        form = ProductForm(data=self.payload(quantity=999))

        self.assertTrue(form.is_valid(), form.errors)
        self.assertNotIn('quantity', form.fields)
        self.assertEqual(form.save().quantity, 0)

    def test_missing_required_fields(self):
        form = ProductForm(data=self.payload(title='', category='', cost_price=''))

        self.assertFalse(form.is_valid())
        for field in ('title', 'category', 'cost_price'):
            self.assertEqual(form.errors[field], ['Este campo é obrigatório.'])

    def test_invalid_price_and_unknown_brand(self):
        form = ProductForm(data=self.payload(selling_price='abc', brand=9999))

        self.assertFalse(form.is_valid())
        self.assertEqual(form.errors['selling_price'], ['Informe um número.'])
        self.assertIn('brand', form.errors)


class ProductListFilterTests(ProductFixtureMixin, TestCase):

    def setUp(self):
        super().setUp()
        self.other_category = Category.objects.create(name='Periféricos')
        self.other_brand = Brand.objects.create(name='Globex')
        Product.objects.create(
            title='Teclado Mecânico',
            category=self.other_category,
            brand=self.other_brand,
            serie_number='TC-002',
            cost_price=Decimal('80.00'),
            selling_price=Decimal('120.00'),
        )
        self.client.force_login(User.objects.create_superuser('admin', password='senha-segura-123'))
        self.url = reverse('product_list')

    def assert_only_notebook(self, params):
        response = self.client.get(self.url, params)

        self.assertEqual(response.status_code, 200)
        titles = [product.title for product in response.context['products']]
        self.assertEqual(titles, ['Notebook Pro'])
        self.assertContains(response, 'Notebook Pro')
        self.assertNotContains(response, 'Teclado Mecânico')

    def test_filter_by_title_icontains(self):
        self.assert_only_notebook({'title': 'notebook'})

    def test_filter_by_serie_number(self):
        self.assert_only_notebook({'serie_number': 'nb-0'})

    def test_filter_by_category_id(self):
        self.assert_only_notebook({'category': self.category.pk})

    def test_filter_by_brand_id(self):
        self.assert_only_notebook({'brand': self.brand.pk})

    def test_without_filter_lists_all(self):
        response = self.client.get(self.url)

        titles = [product.title for product in response.context['products']]
        self.assertEqual(titles, ['Notebook Pro', 'Teclado Mecânico'])


class ProductMinStockTests(ProductFixtureMixin, TestCase):

    def test_model_default_min_stock_is_5(self):
        self.assertEqual(self.product.min_stock, 5)

    def test_form_saves_explicit_min_stock(self):
        form = ProductForm(data=self.payload(min_stock='12'))

        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(form.save().min_stock, 12)

    def test_form_without_min_stock_saves_default(self):
        form = ProductForm(data=self.payload())

        self.assertTrue(form.is_valid(), form.errors)
        self.assertFalse(form.fields['min_stock'].required)
        self.assertEqual(form.save().min_stock, 5)

    def test_form_with_empty_min_stock_saves_default(self):
        form = ProductForm(data=self.payload(min_stock=''))

        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(form.save().min_stock, 5)

    def test_form_rejects_negative_min_stock(self):
        form = ProductForm(data=self.payload(min_stock='-1'))

        self.assertFalse(form.is_valid())
        self.assertIn('min_stock', form.errors)

    def test_form_field_label_and_widget(self):
        field = ProductForm().fields['min_stock']

        self.assertEqual(field.label, 'Estoque Mínimo')
        self.assertEqual(field.widget.attrs['class'], 'form-control')
        self.assertEqual(field.widget.attrs['min'], 0)

    def test_api_create_without_min_stock_defaults_to_5(self):
        create_user('gestor', 'products.view_product', 'products.add_product')
        client = jwt_client('gestor')

        response = client.post(reverse('products-create-list-api-view'), self.payload(), format='json')

        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(response.data['min_stock'], 5)
        self.assertEqual(Product.objects.get(title='Mouse Sem Fio').min_stock, 5)
