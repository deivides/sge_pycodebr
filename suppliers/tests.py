from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse
from rest_framework.test import APIClient

from app.testing import create_user, jwt_client

from .forms import SupplierForm
from .models import Supplier


class SupplierAPITests(TestCase):

    def setUp(self):
        self.supplier = Supplier.objects.create(name='Distribuidora XYZ', description='Fornecedor padrão')
        create_user(
            'gestor',
            'suppliers.view_supplier', 'suppliers.add_supplier',
            'suppliers.change_supplier', 'suppliers.delete_supplier',
        )
        self.client = jwt_client('gestor')
        self.list_url = reverse('supplier-create-list-api-view')
        self.detail_url = reverse('supplier-detail-api-view', args=[self.supplier.pk])

    def test_list(self):
        response = self.client.get(self.list_url)

        self.assertEqual(response.status_code, 200)
        self.assertEqual([item['name'] for item in response.data['results']], ['Distribuidora XYZ'])

    def test_create(self):
        response = self.client.post(self.list_url, {'name': 'Atacado Sul'}, format='json')

        self.assertEqual(response.status_code, 201, response.data)
        self.assertTrue(Supplier.objects.filter(name='Atacado Sul').exists())

    def test_create_without_name_returns_400(self):
        response = self.client.post(self.list_url, {'description': 'Sem nome'}, format='json')

        self.assertEqual(response.status_code, 400)
        self.assertIn('name', response.data)
        self.assertEqual(Supplier.objects.count(), 1)

    def test_retrieve(self):
        response = self.client.get(self.detail_url)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['name'], 'Distribuidora XYZ')

    def test_update(self):
        response = self.client.put(
            self.detail_url, {'name': 'Distribuidora ABC', 'description': 'Atualizada'}, format='json'
        )

        self.assertEqual(response.status_code, 200, response.data)
        self.supplier.refresh_from_db()
        self.assertEqual(self.supplier.name, 'Distribuidora ABC')

    def test_partial_update(self):
        response = self.client.patch(self.detail_url, {'description': 'Parcial'}, format='json')

        self.assertEqual(response.status_code, 200, response.data)
        self.supplier.refresh_from_db()
        self.assertEqual(self.supplier.description, 'Parcial')

    def test_delete(self):
        response = self.client.delete(self.detail_url)

        self.assertEqual(response.status_code, 204)
        self.assertFalse(Supplier.objects.filter(pk=self.supplier.pk).exists())


class SupplierAPIAuthTests(TestCase):

    def setUp(self):
        self.supplier = Supplier.objects.create(name='Distribuidora XYZ')
        self.list_url = reverse('supplier-create-list-api-view')
        self.detail_url = reverse('supplier-detail-api-view', args=[self.supplier.pk])

    def test_requests_without_token_return_401(self):
        client = APIClient()
        self.assertEqual(client.get(self.list_url).status_code, 401)
        self.assertEqual(client.post(self.list_url, {'name': 'X'}, format='json').status_code, 401)
        self.assertEqual(client.delete(self.detail_url).status_code, 401)

    def test_user_without_view_permission_gets_403(self):
        create_user('sem_perfil')
        client = jwt_client('sem_perfil')

        self.assertEqual(client.get(self.list_url).status_code, 403)
        self.assertEqual(client.get(self.detail_url).status_code, 403)

    def test_reader_cannot_write(self):
        create_user('leitor', 'suppliers.view_supplier')
        client = jwt_client('leitor')

        self.assertEqual(client.get(self.list_url).status_code, 200)
        self.assertEqual(client.post(self.list_url, {'name': 'X'}, format='json').status_code, 403)
        self.assertEqual(client.patch(self.detail_url, {'name': 'X'}, format='json').status_code, 403)
        self.assertEqual(client.delete(self.detail_url).status_code, 403)
        self.assertTrue(Supplier.objects.filter(pk=self.supplier.pk, name='Distribuidora XYZ').exists())


class SupplierFormTests(TestCase):

    def test_valid_form(self):
        form = SupplierForm(data={'name': 'Distribuidora XYZ', 'description': ''})

        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(form.save().name, 'Distribuidora XYZ')

    def test_name_is_required(self):
        form = SupplierForm(data={'name': '', 'description': 'Sem nome'})

        self.assertFalse(form.is_valid())
        self.assertEqual(form.errors['name'], ['Este campo é obrigatório.'])


class SupplierListFilterTests(TestCase):

    def setUp(self):
        Supplier.objects.create(name='Distribuidora XYZ')
        Supplier.objects.create(name='Atacado Sul')
        self.client.force_login(User.objects.create_superuser('admin', password='senha-segura-123'))

    def test_filter_by_name_icontains(self):
        response = self.client.get(reverse('supplier_list'), {'name': 'xyz'})

        self.assertEqual(response.status_code, 200)
        names = [supplier.name for supplier in response.context['suppliers']]
        self.assertEqual(names, ['Distribuidora XYZ'])
        self.assertContains(response, 'Distribuidora XYZ')
        self.assertNotContains(response, 'Atacado Sul')

    def test_without_filter_lists_all(self):
        response = self.client.get(reverse('supplier_list'))

        names = [supplier.name for supplier in response.context['suppliers']]
        self.assertEqual(names, ['Atacado Sul', 'Distribuidora XYZ'])
