from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse
from rest_framework.test import APIClient

from app.testing import create_user, jwt_client

from .forms import BrandForm
from .models import Brand


class BrandAPITests(TestCase):

    def setUp(self):
        self.brand = Brand.objects.create(name='Acme', description='Marca padrão')
        create_user(
            'gestor',
            'brands.view_brand', 'brands.add_brand', 'brands.change_brand', 'brands.delete_brand',
        )
        self.client = jwt_client('gestor')
        self.list_url = reverse('brand-create-list-api-view')
        self.detail_url = reverse('brand-detail-api-view', args=[self.brand.pk])

    def test_list(self):
        response = self.client.get(self.list_url)

        self.assertEqual(response.status_code, 200)
        self.assertEqual([item['name'] for item in response.data['results']], ['Acme'])

    def test_create(self):
        response = self.client.post(self.list_url, {'name': 'Globex'}, format='json')

        self.assertEqual(response.status_code, 201, response.data)
        self.assertTrue(Brand.objects.filter(name='Globex').exists())

    def test_create_without_name_returns_400(self):
        response = self.client.post(self.list_url, {'description': 'Sem nome'}, format='json')

        self.assertEqual(response.status_code, 400)
        self.assertIn('name', response.data)
        self.assertEqual(Brand.objects.count(), 1)

    def test_retrieve(self):
        response = self.client.get(self.detail_url)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['name'], 'Acme')

    def test_update(self):
        response = self.client.put(
            self.detail_url, {'name': 'Acme Corp', 'description': 'Atualizada'}, format='json'
        )

        self.assertEqual(response.status_code, 200, response.data)
        self.brand.refresh_from_db()
        self.assertEqual(self.brand.name, 'Acme Corp')

    def test_partial_update(self):
        response = self.client.patch(self.detail_url, {'description': 'Parcial'}, format='json')

        self.assertEqual(response.status_code, 200, response.data)
        self.brand.refresh_from_db()
        self.assertEqual(self.brand.description, 'Parcial')

    def test_delete(self):
        response = self.client.delete(self.detail_url)

        self.assertEqual(response.status_code, 204)
        self.assertFalse(Brand.objects.filter(pk=self.brand.pk).exists())


class BrandAPIAuthTests(TestCase):

    def setUp(self):
        self.brand = Brand.objects.create(name='Acme')
        self.list_url = reverse('brand-create-list-api-view')
        self.detail_url = reverse('brand-detail-api-view', args=[self.brand.pk])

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
        create_user('leitor', 'brands.view_brand')
        client = jwt_client('leitor')

        self.assertEqual(client.get(self.list_url).status_code, 200)
        self.assertEqual(client.post(self.list_url, {'name': 'X'}, format='json').status_code, 403)
        self.assertEqual(client.patch(self.detail_url, {'name': 'X'}, format='json').status_code, 403)
        self.assertEqual(client.delete(self.detail_url).status_code, 403)
        self.assertTrue(Brand.objects.filter(pk=self.brand.pk, name='Acme').exists())


class BrandFormTests(TestCase):

    def test_valid_form(self):
        form = BrandForm(data={'name': 'Acme', 'description': ''})

        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(form.save().name, 'Acme')

    def test_name_is_required(self):
        form = BrandForm(data={'name': '', 'description': 'Sem nome'})

        self.assertFalse(form.is_valid())
        self.assertEqual(form.errors['name'], ['Este campo é obrigatório.'])


class BrandListFilterTests(TestCase):

    def setUp(self):
        Brand.objects.create(name='Acme')
        Brand.objects.create(name='Globex')
        self.client.force_login(User.objects.create_superuser('admin', password='senha-segura-123'))

    def test_filter_by_name_icontains(self):
        response = self.client.get(reverse('brand_list'), {'name': 'acm'})

        self.assertEqual(response.status_code, 200)
        names = [brand.name for brand in response.context['brands']]
        self.assertEqual(names, ['Acme'])
        self.assertContains(response, 'Acme')
        self.assertNotContains(response, 'Globex')

    def test_without_filter_lists_all(self):
        response = self.client.get(reverse('brand_list'))

        self.assertEqual([brand.name for brand in response.context['brands']], ['Acme', 'Globex'])
