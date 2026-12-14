from decimal import Decimal
from unittest import mock

from django.contrib.auth.models import Permission, User
from django.core.exceptions import ValidationError
from django.test import RequestFactory, TestCase
from django.urls import reverse
from rest_framework.test import APIClient

from brands.models import Brand
from categories.models import Category
from products.models import Product

from . import forms, views
from .models import Outflow


def make_product(quantity=10, title='Notebook Pro'):
    return Product.objects.create(
        title=title,
        category=Category.objects.create(name='Informática'),
        brand=Brand.objects.create(name='Acme'),
        cost_price=Decimal('100.00'),
        selling_price=Decimal('150.00'),
        quantity=quantity,
    )


def expected_message(title, available):
    return (
        f'Não é possível registrar a saída: estoque insuficiente para o produto '
        f'"{title}" (disponível: {available} unidades).'
    )


class OutflowModelTests(TestCase):

    def setUp(self):
        self.product = make_product(quantity=10)

    def test_valid_outflow_subtracts_quantity_via_signal(self):
        Outflow.objects.create(product=self.product, quantity=4)

        self.product.refresh_from_db()
        self.assertEqual(self.product.quantity, 6)

    def test_outflow_larger_than_stock_is_rejected_and_quantity_unchanged(self):
        outflow = Outflow(product=self.product, quantity=11)

        with self.assertRaises(ValidationError) as ctx:
            outflow.full_clean()

        self.assertEqual(
            ctx.exception.message_dict['quantity'],
            [expected_message('Notebook Pro', 10)],
        )
        self.assertFalse(Outflow.objects.exists())
        self.product.refresh_from_db()
        self.assertEqual(self.product.quantity, 10)

    def test_full_clean_allows_quantity_equal_to_stock(self):
        Outflow(product=self.product, quantity=10).full_clean()

    def test_full_clean_rejects_quantity_one_above_stock(self):
        with self.assertRaises(ValidationError) as ctx:
            Outflow(product=self.product, quantity=11).full_clean()

        self.assertIn('quantity', ctx.exception.message_dict)

    def test_existing_outflow_is_not_revalidated_against_current_stock(self):
        outflow = Outflow.objects.create(product=self.product, quantity=10)
        outflow.refresh_from_db()

        # Stock is now 0; the saved outflow must still validate.
        outflow.full_clean()


class OutflowFormTests(TestCase):

    def setUp(self):
        self.product = make_product(quantity=5)

    def test_form_rejects_quantity_above_stock_with_single_message(self):
        form = forms.OutflowForm(data={'product': self.product.pk, 'quantity': 6})

        self.assertFalse(form.is_valid())
        self.assertEqual(form.errors['quantity'], [expected_message('Notebook Pro', 5)])

    def test_form_accepts_quantity_equal_to_stock(self):
        form = forms.OutflowForm(data={'product': self.product.pk, 'quantity': 5})

        self.assertTrue(form.is_valid(), form.errors)

    def test_form_without_product_does_not_crash(self):
        form = forms.OutflowForm(data={'quantity': 5})

        self.assertFalse(form.is_valid())
        self.assertIn('product', form.errors)


class OutflowCreateViewTests(TestCase):

    def setUp(self):
        self.product = make_product(quantity=10)
        self.user = User.objects.create_user('operador', password='senha-segura-123')
        self.user.user_permissions.add(Permission.objects.get(codename='add_outflow'))
        self.url = reverse('outflow_create')

    def test_view_creates_valid_outflow(self):
        self.client.force_login(self.user)

        response = self.client.post(self.url, {'product': self.product.pk, 'quantity': 3})

        self.assertRedirects(response, reverse('outflow_list'), fetch_redirect_response=False)
        self.product.refresh_from_db()
        self.assertEqual(self.product.quantity, 7)

    def test_view_rejects_outflow_above_stock(self):
        self.client.force_login(self.user)

        response = self.client.post(self.url, {'product': self.product.pk, 'quantity': 11})

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'estoque insuficiente')
        self.assertFalse(Outflow.objects.exists())
        self.product.refresh_from_db()
        self.assertEqual(self.product.quantity, 10)

    def test_view_rechecks_stock_on_locked_row_after_form_validation(self):
        # Simulated race: the form validated against stock 10, then another
        # outflow consumed stock before this one was saved.
        form = forms.OutflowForm(data={'product': self.product.pk, 'quantity': 8})
        self.assertTrue(form.is_valid(), form.errors)
        Product.objects.filter(pk=self.product.pk).update(quantity=5)

        request = RequestFactory().post(self.url)
        request.user = self.user
        view = views.OutflowCreateView()
        view.setup(request)
        view.object = None
        response = view.form_valid(form)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(form.errors['quantity'], [expected_message('Notebook Pro', 5)])
        self.assertFalse(Outflow.objects.exists())
        self.product.refresh_from_db()
        self.assertEqual(self.product.quantity, 5)


class OutflowAPITests(TestCase):

    def setUp(self):
        self.product = make_product(quantity=10)
        user = User.objects.create_user('api', password='senha-segura-123')
        user.user_permissions.add(
            Permission.objects.get(codename='add_outflow'),
            Permission.objects.get(codename='view_outflow'),
        )
        self.client = APIClient()
        self.client.force_authenticate(user=user)
        self.url = reverse('outflow-create-list-api-view')

    def test_api_creates_valid_outflow(self):
        response = self.client.post(self.url, {'product': self.product.pk, 'quantity': 10}, format='json')

        self.assertEqual(response.status_code, 201, response.data)
        self.product.refresh_from_db()
        self.assertEqual(self.product.quantity, 0)

    def test_api_rejects_outflow_above_stock(self):
        response = self.client.post(self.url, {'product': self.product.pk, 'quantity': 11}, format='json')

        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.data['quantity'], [expected_message('Notebook Pro', 10)])
        self.assertFalse(Outflow.objects.exists())
        self.product.refresh_from_db()
        self.assertEqual(self.product.quantity, 10)

    def test_api_rechecks_stock_on_locked_row(self):
        # Simulated race: bypass the serializer check so only the locked
        # re-check in perform_create can stop the outflow.
        Product.objects.filter(pk=self.product.pk).update(quantity=5)
        with mock.patch('outflows.serializer.validate_stock'):
            response = self.client.post(self.url, {'product': self.product.pk, 'quantity': 8}, format='json')

        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.data['quantity'], [expected_message('Notebook Pro', 5)])
        self.assertFalse(Outflow.objects.exists())
        self.product.refresh_from_db()
        self.assertEqual(self.product.quantity, 5)
