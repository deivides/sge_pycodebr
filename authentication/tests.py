from django.core.cache import cache
from django.test import TestCase
from django.urls import reverse
from rest_framework.test import APIClient

from app.testing import create_user, obtain_tokens


class JWTAuthenticationTests(TestCase):

    def setUp(self):
        cache.clear()
        self.user = create_user('gestor', 'brands.view_brand')
        self.list_url = reverse('brand-create-list-api-view')

    def test_valid_credentials_return_access_and_refresh_tokens(self):
        response = obtain_tokens('gestor')

        self.assertEqual(response.status_code, 200)
        self.assertIn('access', response.data)
        self.assertIn('refresh', response.data)

    def test_wrong_password_returns_401(self):
        response = obtain_tokens('gestor', password='senha-errada')

        self.assertEqual(response.status_code, 401)
        self.assertNotIn('access', response.data)

    def test_access_token_authenticates_api_requests(self):
        access = obtain_tokens('gestor').data['access']
        client = APIClient()

        response = client.get(self.list_url, HTTP_AUTHORIZATION=f'Bearer {access}')

        self.assertEqual(response.status_code, 200)

    def test_refresh_token_returns_new_access_token(self):
        refresh = obtain_tokens('gestor').data['refresh']

        response = APIClient().post(reverse('token_refresh'), {'refresh': refresh}, format='json')

        self.assertEqual(response.status_code, 200)
        self.assertIn('access', response.data)
        api_response = APIClient().get(
            self.list_url, HTTP_AUTHORIZATION=f'Bearer {response.data["access"]}'
        )
        self.assertEqual(api_response.status_code, 200)

    def test_invalid_refresh_token_returns_401(self):
        response = APIClient().post(reverse('token_refresh'), {'refresh': 'invalido'}, format='json')

        self.assertEqual(response.status_code, 401)

    def test_garbage_bearer_token_returns_401(self):
        response = APIClient().get(self.list_url, HTTP_AUTHORIZATION='Bearer token-invalido')

        self.assertEqual(response.status_code, 401)

    def test_request_without_token_returns_401(self):
        response = APIClient().get(self.list_url)

        self.assertEqual(response.status_code, 401)
