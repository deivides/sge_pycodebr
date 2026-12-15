from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse
from rest_framework.test import APIClient

from app.testing import create_user, jwt_client

from .forms import CategoryForm
from .models import Category


class CategoryAPITests(TestCase):

    def setUp(self):
        self.category = Category.objects.create(name='Informática', description='Categoria padrão')
        create_user(
            'gestor',
            'categories.view_category', 'categories.add_category',
            'categories.change_category', 'categories.delete_category',
        )
        self.client = jwt_client('gestor')
        self.list_url = reverse('category-create-list-api-view')
        self.detail_url = reverse('category-detail-api-view', args=[self.category.pk])

    def test_list(self):
        response = self.client.get(self.list_url)

        self.assertEqual(response.status_code, 200)
        self.assertEqual([item['name'] for item in response.data['results']], ['Informática'])

    def test_create(self):
        response = self.client.post(self.list_url, {'name': 'Eletrodomésticos'}, format='json')

        self.assertEqual(response.status_code, 201, response.data)
        self.assertTrue(Category.objects.filter(name='Eletrodomésticos').exists())

    def test_create_without_name_returns_400(self):
        response = self.client.post(self.list_url, {'description': 'Sem nome'}, format='json')

        self.assertEqual(response.status_code, 400)
        self.assertIn('name', response.data)
        self.assertEqual(Category.objects.count(), 1)

    def test_retrieve(self):
        response = self.client.get(self.detail_url)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['name'], 'Informática')

    def test_update(self):
        response = self.client.put(
            self.detail_url, {'name': 'Tecnologia', 'description': 'Atualizada'}, format='json'
        )

        self.assertEqual(response.status_code, 200, response.data)
        self.category.refresh_from_db()
        self.assertEqual(self.category.name, 'Tecnologia')

    def test_partial_update(self):
        response = self.client.patch(self.detail_url, {'description': 'Parcial'}, format='json')

        self.assertEqual(response.status_code, 200, response.data)
        self.category.refresh_from_db()
        self.assertEqual(self.category.description, 'Parcial')

    def test_delete(self):
        response = self.client.delete(self.detail_url)

        self.assertEqual(response.status_code, 204)
        self.assertFalse(Category.objects.filter(pk=self.category.pk).exists())


class CategoryAPIAuthTests(TestCase):

    def setUp(self):
        self.category = Category.objects.create(name='Informática')
        self.list_url = reverse('category-create-list-api-view')
        self.detail_url = reverse('category-detail-api-view', args=[self.category.pk])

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
        create_user('leitor', 'categories.view_category')
        client = jwt_client('leitor')

        self.assertEqual(client.get(self.list_url).status_code, 200)
        self.assertEqual(client.post(self.list_url, {'name': 'X'}, format='json').status_code, 403)
        self.assertEqual(client.patch(self.detail_url, {'name': 'X'}, format='json').status_code, 403)
        self.assertEqual(client.delete(self.detail_url).status_code, 403)
        self.assertTrue(Category.objects.filter(pk=self.category.pk, name='Informática').exists())


class CategoryFormTests(TestCase):

    def test_valid_form(self):
        form = CategoryForm(data={'name': 'Informática', 'description': ''})

        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(form.save().name, 'Informática')

    def test_name_is_required(self):
        form = CategoryForm(data={'name': '', 'description': 'Sem nome'})

        self.assertFalse(form.is_valid())
        self.assertEqual(form.errors['name'], ['Este campo é obrigatório.'])


class CategoryListFilterTests(TestCase):

    def setUp(self):
        Category.objects.create(name='Informática')
        Category.objects.create(name='Eletrodomésticos')
        self.client.force_login(User.objects.create_superuser('admin', password='senha-segura-123'))

    def test_filter_by_name_icontains(self):
        response = self.client.get(reverse('category_list'), {'name': 'INFORM'})

        self.assertEqual(response.status_code, 200)
        names = [category.name for category in response.context['categories']]
        self.assertEqual(names, ['Informática'])
        self.assertContains(response, 'Informática')
        self.assertNotContains(response, 'Eletrodomésticos')

    def test_without_filter_lists_all(self):
        response = self.client.get(reverse('category_list'))

        names = [category.name for category in response.context['categories']]
        self.assertEqual(names, ['Eletrodomésticos', 'Informática'])
