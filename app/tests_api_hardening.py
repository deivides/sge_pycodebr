"""Sprint 5 (RF-06) tests: global pagination, consistent error payloads and throttling."""
from decimal import Decimal
from unittest import mock

from django.conf import settings
from django.core.cache import cache
from django.test import TestCase, override_settings
from django.urls import reverse
from rest_framework.test import APIClient
from rest_framework.throttling import SimpleRateThrottle

from brands.models import Brand
from categories.models import Category
from products.models import Product

from .testing import create_user, jwt_client

LOW_RATES = {'anon': '2/min', 'user': '3/min'}


def low_throttle_rates(test_class):
    """Apply low throttle rates to a test class.

    override_settings refreshes DRF's api_settings, but SimpleRateThrottle.THROTTLE_RATES
    is bound at import time, so it must be patched as well.
    """
    test_class = override_settings(
        REST_FRAMEWORK={**settings.REST_FRAMEWORK, 'DEFAULT_THROTTLE_RATES': LOW_RATES},
    )(test_class)
    return mock.patch.object(SimpleRateThrottle, 'THROTTLE_RATES', LOW_RATES)(test_class)


class PaginationTests(TestCase):

    def setUp(self):
        create_user('leitor', 'brands.view_brand', 'products.view_product')
        self.client = jwt_client('leitor')
        self.url = reverse('brand-create-list-api-view')
        for index in range(12):
            Brand.objects.create(name=f'Marca {index:02d}')

    def test_first_page_envelope(self):
        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(set(response.data), {'count', 'next', 'previous', 'results'})
        self.assertEqual(response.data['count'], 12)
        self.assertEqual(len(response.data['results']), 10)
        self.assertIsNotNone(response.data['next'])
        self.assertIsNone(response.data['previous'])

    def test_second_page(self):
        response = self.client.get(self.url, {'page': 2})

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['count'], 12)
        self.assertEqual(len(response.data['results']), 2)
        self.assertIsNotNone(response.data['previous'])
        self.assertIsNone(response.data['next'])

    def test_invalid_page_returns_404_with_error_payload(self):
        response = self.client.get(self.url, {'page': 99})

        self.assertEqual(response.status_code, 404)
        self.assertIn('detail', response.data)
        self.assertEqual(response.data['code'], 'not_found')

    def test_products_list_is_paginated_too(self):
        category = Category.objects.create(name='Informática')
        brand = Brand.objects.first()
        for index in range(11):
            Product.objects.create(
                title=f'Produto {index:02d}', category=category, brand=brand,
                cost_price=Decimal('1.00'), selling_price=Decimal('2.00'), quantity=1,
            )

        response = self.client.get(reverse('products-create-list-api-view'))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['count'], 11)
        self.assertEqual(len(response.data['results']), 10)
        self.assertIsNotNone(response.data['next'])


class ErrorPayloadTests(TestCase):

    def setUp(self):
        cache.clear()
        self.list_url = reverse('brand-create-list-api-view')

    def test_validation_error_keeps_field_keys_and_adds_detail_and_code(self):
        create_user('gestor', 'brands.view_brand', 'brands.add_brand')
        client = jwt_client('gestor')

        response = client.post(self.list_url, {'description': 'Sem nome'}, format='json')

        self.assertEqual(response.status_code, 400)
        self.assertIn('name', response.data)
        self.assertIsInstance(response.data['name'], list)
        self.assertEqual(response.data['detail'], 'Erro de validação.')
        self.assertEqual(response.data['code'], 'invalid')

    def test_missing_token_returns_not_authenticated(self):
        response = APIClient().get(self.list_url)

        self.assertEqual(response.status_code, 401)
        self.assertIn('detail', response.data)
        self.assertEqual(response.data['code'], 'not_authenticated')

    def test_invalid_bearer_returns_token_not_valid(self):
        response = APIClient().get(self.list_url, HTTP_AUTHORIZATION='Bearer token-invalido')

        self.assertEqual(response.status_code, 401)
        self.assertIn('detail', response.data)
        self.assertEqual(response.data['code'], 'token_not_valid')

    def test_missing_permission_returns_permission_denied(self):
        create_user('sem_perfil')
        client = jwt_client('sem_perfil')

        response = client.get(self.list_url)

        self.assertEqual(response.status_code, 403)
        self.assertIn('detail', response.data)
        self.assertEqual(response.data['code'], 'permission_denied')

    def test_unknown_pk_returns_not_found(self):
        create_user('leitor', 'brands.view_brand')
        client = jwt_client('leitor')

        response = client.get(reverse('brand-detail-api-view', args=[999999]))

        self.assertEqual(response.status_code, 404)
        self.assertIn('detail', response.data)
        self.assertEqual(response.data['code'], 'not_found')


@low_throttle_rates
class ThrottlingTests(TestCase):

    def setUp(self):
        cache.clear()
        self.token_url = reverse('token_obtain_pair')
        self.list_url = reverse('brand-create-list-api-view')

    def tearDown(self):
        cache.clear()

    def assert_throttled(self, response):
        self.assertEqual(response.status_code, 429)
        self.assertIn('detail', response.data)
        self.assertEqual(response.data['code'], 'throttled')
        self.assertIsInstance(response.data['retry_after'], int)
        self.assertGreater(response.data['retry_after'], 0)
        self.assertIn('Retry-After', response.headers)

    def test_anonymous_is_throttled_after_its_rate(self):
        client = APIClient()
        payload = {'username': 'ninguem', 'password': 'errada'}

        for _ in range(2):
            self.assertEqual(client.post(self.token_url, payload, format='json').status_code, 401)

        self.assert_throttled(client.post(self.token_url, payload, format='json'))

    def test_user_is_throttled_after_its_rate(self):
        create_user('leitor', 'brands.view_brand')
        client = jwt_client('leitor')

        for _ in range(3):
            self.assertEqual(client.get(self.list_url).status_code, 200)

        self.assert_throttled(client.get(self.list_url))

    def test_each_user_has_an_independent_bucket(self):
        create_user('leitor', 'brands.view_brand')
        create_user('outro', 'brands.view_brand')
        first = jwt_client('leitor')
        second = jwt_client('outro')

        for _ in range(3):
            first.get(self.list_url)
        self.assertEqual(first.get(self.list_url).status_code, 429)

        self.assertEqual(second.get(self.list_url).status_code, 200)
