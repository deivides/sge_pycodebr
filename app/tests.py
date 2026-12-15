from decimal import Decimal
from io import StringIO

from django.contrib.auth.models import Group, Permission, User
from django.core.cache import cache
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse
from rest_framework.test import APIClient

from brands.models import Brand
from categories.models import Category
from inflows.models import Inflow
from outflows.models import Outflow
from products.models import Product
from suppliers.models import Supplier

DOMAIN_APPS = ('brands', 'categories', 'suppliers', 'products', 'inflows', 'outflows')
PASSWORD = 'senha-segura-123'

OPERATOR_PERMISSIONS = {
    'brands.view_brand',
    'categories.view_category',
    'suppliers.view_supplier',
    'products.view_product',
    'inflows.view_inflow',
    'inflows.add_inflow',
    'outflows.view_outflow',
    'outflows.add_outflow',
}


def run_seed_groups():
    call_command('seed_groups', stdout=StringIO())


def qualified_permissions(group):
    return {
        f'{perm.content_type.app_label}.{perm.codename}'
        for perm in group.permissions.select_related('content_type')
    }


def all_domain_permissions():
    return {
        f'{perm.content_type.app_label}.{perm.codename}'
        for perm in Permission.objects.filter(
            content_type__app_label__in=DOMAIN_APPS
        ).select_related('content_type')
    }


class SeedGroupsCommandTests(TestCase):

    def test_gestor_gets_all_domain_permissions(self):
        run_seed_groups()

        gestor = Group.objects.get(name='Gestor')
        self.assertEqual(qualified_permissions(gestor), all_domain_permissions())
        self.assertIn('products.delete_product', qualified_permissions(gestor))

    def test_operador_gets_only_query_and_movement_permissions(self):
        run_seed_groups()

        operador = Group.objects.get(name='Operador')
        self.assertEqual(qualified_permissions(operador), OPERATOR_PERMISSIONS)

    def test_command_is_idempotent(self):
        run_seed_groups()
        run_seed_groups()

        self.assertEqual(Group.objects.filter(name__in=['Gestor', 'Operador']).count(), 2)
        self.assertEqual(
            qualified_permissions(Group.objects.get(name='Operador')),
            OPERATOR_PERMISSIONS,
        )

    def test_command_resets_drifted_permissions(self):
        run_seed_groups()
        operador = Group.objects.get(name='Operador')
        gestor = Group.objects.get(name='Gestor')
        delete_product = Permission.objects.get(codename='delete_product')
        operador.permissions.add(delete_product)
        gestor.permissions.remove(delete_product)

        run_seed_groups()

        self.assertEqual(qualified_permissions(operador), OPERATOR_PERMISSIONS)
        self.assertIn('products.delete_product', qualified_permissions(gestor))


class ProfileTestCase(TestCase):
    """Fixtures shared by the HTML and API permission tests."""

    @classmethod
    def setUpTestData(cls):
        run_seed_groups()
        cls.brand = Brand.objects.create(name='Acme')
        cls.category = Category.objects.create(name='Informática')
        cls.supplier = Supplier.objects.create(name='Distribuidora XYZ')
        cls.product = Product.objects.create(
            title='Notebook Pro',
            category=cls.category,
            brand=cls.brand,
            cost_price=Decimal('100.00'),
            selling_price=Decimal('150.00'),
            quantity=20,
        )
        cls.inflow = Inflow.objects.create(
            supplier=cls.supplier, product=cls.product, quantity=5,
        )
        cls.outflow = Outflow.objects.create(product=cls.product, quantity=3)
        cls.product.refresh_from_db()
        cls.initial_stock = cls.product.quantity

        cls.gestor = User.objects.create_user('gestor_teste', password=PASSWORD)
        cls.gestor.groups.add(Group.objects.get(name='Gestor'))
        cls.operador = User.objects.create_user('operador_teste', password=PASSWORD)
        cls.operador.groups.add(Group.objects.get(name='Operador'))
        cls.sem_perfil = User.objects.create_user('sem_perfil_teste', password=PASSWORD)

        cls.login_only_html_urls = [reverse('home')]
        cls.operator_html_urls = [
            reverse('product_list'),
            reverse('product_detail', args=[cls.product.pk]),
            reverse('brand_list'),
            reverse('brand_detail', args=[cls.brand.pk]),
            reverse('category_list'),
            reverse('category_detail', args=[cls.category.pk]),
            reverse('supplier_list'),
            reverse('supplier_detail', args=[cls.supplier.pk]),
            reverse('inflow_list'),
            reverse('inflow_detail', args=[cls.inflow.pk]),
            reverse('inflow_create'),
            reverse('outflow_list'),
            reverse('outflow_detail', args=[cls.outflow.pk]),
            reverse('outflow_create'),
        ]
        cls.manager_html_urls = [
            reverse('product_create'),
            reverse('product_update', args=[cls.product.pk]),
            reverse('product_delete', args=[cls.product.pk]),
            reverse('brand_create'),
            reverse('brand_update', args=[cls.brand.pk]),
            reverse('brand_delete', args=[cls.brand.pk]),
            reverse('category_create'),
            reverse('category_update', args=[cls.category.pk]),
            reverse('category_delete', args=[cls.category.pk]),
            reverse('supplier_create'),
            reverse('supplier_update', args=[cls.supplier.pk]),
            reverse('supplier_delete', args=[cls.supplier.pk]),
        ]
        cls.all_html_urls = cls.login_only_html_urls + cls.operator_html_urls + cls.manager_html_urls

    def product_payload(self, **overrides):
        payload = {
            'title': 'Mouse Sem Fio',
            'category': self.category.pk,
            'brand': self.brand.pk,
            'description': '',
            'serie_number': 'MSW-1',
            'cost_price': '50.00',
            'selling_price': '80.00',
        }
        payload.update(overrides)
        return payload


class HTMLPermissionTests(ProfileTestCase):

    def test_anonymous_is_redirected_to_login(self):
        for url in self.all_html_urls:
            with self.subTest(url=url):
                response = self.client.get(url)
                self.assertEqual(response.status_code, 302)
                self.assertTrue(response['Location'].startswith(reverse('login')))

    def test_operator_reads_catalog_and_opens_movement_forms(self):
        self.client.force_login(self.operador)

        for url in self.login_only_html_urls + self.operator_html_urls:
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 200)

    def test_operator_is_forbidden_from_management_views(self):
        self.client.force_login(self.operador)

        for url in self.manager_html_urls:
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 403)

    def test_user_without_group_cannot_read_catalog(self):
        self.client.force_login(self.sem_perfil)

        for url in self.operator_html_urls + self.manager_html_urls:
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 403)

    def test_gestor_can_access_every_html_view(self):
        self.client.force_login(self.gestor)

        for url in self.all_html_urls:
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 200)

    def test_operator_can_register_outflow(self):
        self.client.force_login(self.operador)

        response = self.client.post(
            reverse('outflow_create'),
            {'product': self.product.pk, 'quantity': 2},
        )

        self.assertRedirects(
            response, reverse('outflow_list'), fetch_redirect_response=False,
        )
        self.product.refresh_from_db()
        self.assertEqual(self.product.quantity, self.initial_stock - 2)

    def test_operator_can_register_inflow(self):
        self.client.force_login(self.operador)

        response = self.client.post(
            reverse('inflow_create'),
            {'supplier': self.supplier.pk, 'product': self.product.pk, 'quantity': 4},
        )

        self.assertRedirects(
            response, reverse('inflow_list'), fetch_redirect_response=False,
        )
        self.product.refresh_from_db()
        self.assertEqual(self.product.quantity, self.initial_stock + 4)

    def test_operator_cannot_delete_product(self):
        self.client.force_login(self.operador)

        response = self.client.post(
            reverse('product_delete', args=[self.product.pk]),
        )

        self.assertEqual(response.status_code, 403)
        self.assertTrue(Product.objects.filter(pk=self.product.pk).exists())

    def test_operator_cannot_create_brand_or_edit_product(self):
        self.client.force_login(self.operador)

        response = self.client.post(reverse('brand_create'), {'name': 'Nova Marca'})
        self.assertEqual(response.status_code, 403)
        self.assertFalse(Brand.objects.filter(name='Nova Marca').exists())

        response = self.client.post(
            reverse('product_update', args=[self.product.pk]),
            self.product_payload(title='Alterado pelo operador'),
        )
        self.assertEqual(response.status_code, 403)
        self.product.refresh_from_db()
        self.assertEqual(self.product.title, 'Notebook Pro')

    def test_gestor_creates_and_deletes_products(self):
        self.client.force_login(self.gestor)

        response = self.client.post(reverse('product_create'), self.product_payload())
        self.assertRedirects(
            response, reverse('product_list'), fetch_redirect_response=False,
        )
        created = Product.objects.get(title='Mouse Sem Fio')

        response = self.client.post(reverse('product_delete', args=[created.pk]))
        self.assertRedirects(
            response, reverse('product_list'), fetch_redirect_response=False,
        )
        self.assertFalse(Product.objects.filter(pk=created.pk).exists())

    def test_gestor_creates_brand(self):
        self.client.force_login(self.gestor)

        response = self.client.post(
            reverse('brand_create'), {'name': 'Nova Marca', 'description': ''},
        )

        self.assertRedirects(
            response, reverse('brand_list'), fetch_redirect_response=False,
        )
        self.assertTrue(Brand.objects.filter(name='Nova Marca').exists())


class APIPermissionTests(ProfileTestCase):

    def setUp(self):
        cache.clear()
        self.api = APIClient()

    def test_anonymous_gets_401(self):
        urls = [
            reverse('products-create-list-api-view'),
            reverse('products-detail-api-view', args=[self.product.pk]),
            reverse('brand-create-list-api-view'),
            reverse('category-create-list-api-view'),
            reverse('supplier-create-list-api-view'),
            reverse('inflow-create-list-api-view'),
            reverse('outflow-create-list-api-view'),
        ]

        for url in urls:
            with self.subTest(url=url):
                self.assertEqual(self.api.get(url).status_code, 401)

        response = self.api.post(
            reverse('outflow-create-list-api-view'),
            {'product': self.product.pk, 'quantity': 1},
            format='json',
        )
        self.assertEqual(response.status_code, 401)

    def test_operator_reads_api(self):
        self.api.force_authenticate(self.operador)

        for url in [
            reverse('products-create-list-api-view'),
            reverse('products-detail-api-view', args=[self.product.pk]),
            reverse('brand-create-list-api-view'),
            reverse('category-create-list-api-view'),
            reverse('supplier-create-list-api-view'),
            reverse('inflow-create-list-api-view'),
            reverse('outflow-create-list-api-view'),
        ]:
            with self.subTest(url=url):
                self.assertEqual(self.api.get(url).status_code, 200)

    def test_operator_creates_outflow_via_api(self):
        self.api.force_authenticate(self.operador)

        response = self.api.post(
            reverse('outflow-create-list-api-view'),
            {'product': self.product.pk, 'quantity': 2},
            format='json',
        )

        self.assertEqual(response.status_code, 201, response.data)
        self.product.refresh_from_db()
        self.assertEqual(self.product.quantity, self.initial_stock - 2)

    def test_operator_creates_inflow_via_api(self):
        self.api.force_authenticate(self.operador)

        response = self.api.post(
            reverse('inflow-create-list-api-view'),
            {'supplier': self.supplier.pk, 'product': self.product.pk, 'quantity': 3},
            format='json',
        )

        self.assertEqual(response.status_code, 201, response.data)
        self.product.refresh_from_db()
        self.assertEqual(self.product.quantity, self.initial_stock + 3)

    def test_operator_cannot_write_catalog_via_api(self):
        self.api.force_authenticate(self.operador)

        for url, payload in [
            (reverse('products-create-list-api-view'), self.product_payload()),
            (reverse('brand-create-list-api-view'), {'name': 'Nova Marca'}),
            (reverse('category-create-list-api-view'), {'name': 'Nova Categoria'}),
            (reverse('supplier-create-list-api-view'), {'name': 'Nova Fornecedora'}),
        ]:
            with self.subTest(url=url):
                response = self.api.post(url, payload, format='json')
                self.assertEqual(response.status_code, 403)

        product_url = reverse('products-detail-api-view', args=[self.product.pk])
        self.assertEqual(
            self.api.patch(product_url, {'selling_price': '1.00'}, format='json').status_code,
            403,
        )
        self.assertEqual(self.api.delete(product_url).status_code, 403)
        self.assertFalse(Brand.objects.filter(name='Nova Marca').exists())
        self.assertFalse(Category.objects.filter(name='Nova Categoria').exists())
        self.assertFalse(Supplier.objects.filter(name='Nova Fornecedora').exists())
        self.product.refresh_from_db()
        self.assertEqual(self.product.selling_price, Decimal('150.00'))
        self.assertTrue(Product.objects.filter(pk=self.product.pk).exists())

    def test_user_without_group_gets_403(self):
        self.api.force_authenticate(self.sem_perfil)

        self.assertEqual(
            self.api.get(reverse('products-create-list-api-view')).status_code, 403,
        )
        response = self.api.post(
            reverse('outflow-create-list-api-view'),
            {'product': self.product.pk, 'quantity': 1},
            format='json',
        )
        self.assertEqual(response.status_code, 403)
        self.assertFalse(Outflow.objects.filter(quantity=1).exists())

    def test_gestor_has_full_api_access(self):
        self.api.force_authenticate(self.gestor)

        response = self.api.post(
            reverse('products-create-list-api-view'), self.product_payload(),
            format='json',
        )
        self.assertEqual(response.status_code, 201, response.data)
        product_pk = response.data['id']

        product_url = reverse('products-detail-api-view', args=[product_pk])
        response = self.api.patch(product_url, {'selling_price': '99.90'}, format='json')
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(self.api.delete(product_url).status_code, 204)

        response = self.api.post(
            reverse('brand-create-list-api-view'), {'name': 'Nova Marca'},
            format='json',
        )
        self.assertEqual(response.status_code, 201, response.data)
        brand_url = reverse('brand-detail-api-view', args=[response.data['id']])
        response = self.api.patch(brand_url, {'name': 'Outra Marca'}, format='json')
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(self.api.delete(brand_url).status_code, 204)

        response = self.api.post(
            reverse('outflow-create-list-api-view'),
            {'product': self.product.pk, 'quantity': 1},
            format='json',
        )
        self.assertEqual(response.status_code, 201, response.data)
        self.product.refresh_from_db()
        self.assertEqual(self.product.quantity, self.initial_stock - 1)
