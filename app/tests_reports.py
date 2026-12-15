"""Sprint 4 tests: reports (movements, idle products, ABC curve), CSV export and dashboard alerts."""
from datetime import timedelta
from decimal import Decimal

from django.contrib.auth.models import User
from django.core.cache import cache
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from brands.models import Brand
from categories.models import Category
from inflows.models import Inflow
from outflows.models import Outflow
from products.models import Product
from suppliers.models import Supplier

from . import reports
from .testing import TEST_PASSWORD, create_user

REPORT_URLS = (
    'report_movements', 'report_movements_csv',
    'report_idle_products', 'report_idle_products_csv',
    'report_abc', 'report_abc_csv',
)
SALES_URLS = ('report_movements', 'report_movements_csv', 'report_abc', 'report_abc_csv')
IDLE_URLS = ('report_idle_products', 'report_idle_products_csv')


class ReportFixtureMixin:

    def setUp(self):
        cache.clear()
        self.category = Category.objects.create(name='Informática')
        self.brand = Brand.objects.create(name='Acme')
        self.supplier = Supplier.objects.create(name='Distribuidora São João')

    def make_product(self, title, quantity=0, selling_price='10.00', **extra):
        return Product.objects.create(
            title=title, category=self.category, brand=self.brand,
            cost_price=Decimal('1.00'), selling_price=Decimal(selling_price),
            quantity=quantity, **extra,
        )

    def inflow(self, product, quantity, days_ago=0, description=''):
        inflow = Inflow.objects.create(
            product=product, supplier=self.supplier, quantity=quantity, description=description,
        )
        if days_ago:
            Inflow.objects.filter(pk=inflow.pk).update(created_at=timezone.now() - timedelta(days=days_ago))
            inflow.refresh_from_db()
        return inflow

    def outflow(self, product, quantity, days_ago=0, description=''):
        # Keep enough stock so the Sprint 1 validation never gets in the way.
        Product.objects.filter(pk=product.pk).update(quantity=product.quantity + quantity)
        product.refresh_from_db()
        outflow = Outflow.objects.create(product=product, quantity=quantity, description=description)
        if days_ago:
            Outflow.objects.filter(pk=outflow.pk).update(created_at=timezone.now() - timedelta(days=days_ago))
            outflow.refresh_from_db()
        return outflow

    def login_admin(self):
        self.client.force_login(User.objects.create_superuser('admin', password=TEST_PASSWORD))

    def csv_lines(self, response):
        body = response.content.decode('utf-8')
        self.assertTrue(body.startswith('﻿'))
        return body.lstrip('﻿').splitlines()


class ReportPermissionTests(ReportFixtureMixin, TestCase):

    def get(self, name):
        return self.client.get(reverse(name))

    def test_anonymous_is_redirected_to_login(self):
        for name in REPORT_URLS:
            with self.subTest(name=name):
                response = self.get(name)
                self.assertEqual(response.status_code, 302)
                self.assertTrue(response.url.startswith(reverse('login')))

    def test_sales_reports_require_view_outflow(self):
        create_user('sem_perm', 'products.view_product')
        self.client.login(username='sem_perm', password=TEST_PASSWORD)
        for name in SALES_URLS:
            with self.subTest(name=name):
                self.assertEqual(self.get(name).status_code, 403)

        create_user('vendas', 'outflows.view_outflow')
        self.client.login(username='vendas', password=TEST_PASSWORD)
        for name in SALES_URLS:
            with self.subTest(name=name):
                self.assertEqual(self.get(name).status_code, 200)

    def test_idle_report_requires_view_product(self):
        create_user('sem_perm', 'outflows.view_outflow')
        self.client.login(username='sem_perm', password=TEST_PASSWORD)
        for name in IDLE_URLS:
            with self.subTest(name=name):
                self.assertEqual(self.get(name).status_code, 403)

        create_user('estoque', 'products.view_product')
        self.client.login(username='estoque', password=TEST_PASSWORD)
        for name in IDLE_URLS:
            with self.subTest(name=name):
                self.assertEqual(self.get(name).status_code, 200)

    def test_sidebar_links_follow_permissions(self):
        create_user('estoque', 'products.view_product')
        self.client.login(username='estoque', password=TEST_PASSWORD)
        response = self.client.get(reverse('home'))

        self.assertContains(response, reverse('report_idle_products'))
        self.assertNotContains(response, reverse('report_movements'))
        self.assertNotContains(response, reverse('report_abc'))


class MovementReportTests(ReportFixtureMixin, TestCase):

    def setUp(self):
        super().setUp()
        self.login_admin()
        self.url = reverse('report_movements')
        self.notebook = self.make_product('Notebook Pro')
        self.mouse = self.make_product('Mouse Sem Fio')
        self.old_inflow = self.inflow(self.notebook, 7, days_ago=10, description='Compra inicial')
        self.mid_outflow = self.outflow(self.mouse, 2, days_ago=5, description='Venda balcão')
        self.new_inflow = self.inflow(self.mouse, 3, days_ago=1)
        self.new_outflow = self.outflow(self.notebook, 1, description='Venda São Paulo')

    def movements(self, params=None):
        response = self.client.get(self.url, params or {})
        self.assertEqual(response.status_code, 200)
        return response, [(m.kind, m.product, m.quantity) for m in response.context['movements']]

    def test_lists_both_types_newest_first(self):
        response, rows = self.movements()

        self.assertEqual(rows, [
            ('outflow', 'Notebook Pro', 1),
            ('inflow', 'Mouse Sem Fio', 3),
            ('outflow', 'Mouse Sem Fio', 2),
            ('inflow', 'Notebook Pro', 7),
        ])
        self.assertContains(response, 'Entrada')
        self.assertContains(response, 'Saída')
        self.assertContains(response, 'Distribuidora São João')
        self.assertContains(response, 'Exportar CSV')

    def test_filter_by_type(self):
        _, rows = self.movements({'type': 'inflow'})
        self.assertEqual([r[0] for r in rows], ['inflow', 'inflow'])

        _, rows = self.movements({'type': 'outflow'})
        self.assertEqual([r[0] for r in rows], ['outflow', 'outflow'])

        _, rows = self.movements({'type': 'all'})
        self.assertEqual(len(rows), 4)

    def test_filter_by_product_icontains(self):
        _, rows = self.movements({'product': 'notebook'})

        self.assertEqual(rows, [('outflow', 'Notebook Pro', 1), ('inflow', 'Notebook Pro', 7)])

    def test_filter_by_start_and_end_dates(self):
        today = timezone.localdate()
        _, rows = self.movements({'start': str(today - timedelta(days=6))})
        self.assertEqual(len(rows), 3)

        _, rows = self.movements({'end': str(today - timedelta(days=2))})
        self.assertEqual(rows, [('outflow', 'Mouse Sem Fio', 2), ('inflow', 'Notebook Pro', 7)])

        _, rows = self.movements({
            'start': str(today - timedelta(days=5)), 'end': str(today - timedelta(days=5)),
        })
        self.assertEqual(rows, [('outflow', 'Mouse Sem Fio', 2)])

    def test_invalid_dates_are_ignored(self):
        _, rows = self.movements({'start': '31/12/2026', 'end': 'abc', 'type': 'xyz'})

        self.assertEqual(len(rows), 4)

    def test_pagination_keeps_filters(self):
        for _ in range(12):
            self.inflow(self.notebook, 1)

        response, rows = self.movements({'type': 'inflow'})
        self.assertEqual(len(rows), 10)
        self.assertTrue(response.context['is_paginated'])
        self.assertContains(response, '?type=inflow&amp;page=2')

        _, rows = self.movements({'type': 'inflow', 'page': 2})
        self.assertEqual(len(rows), 4)
        self.assertEqual({r[0] for r in rows}, {'inflow'})

    def test_csv_link_carries_filters(self):
        response = self.client.get(self.url, {'product': 'mouse', 'page': 1})

        self.assertEqual(response.context['csv_url'], reverse('report_movements_csv') + '?product=mouse')

    def test_csv_export(self):
        response = self.client.get(reverse('report_movements_csv'), {'product': 'notebook'})

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response['Content-Type'], 'text/csv; charset=utf-8')
        self.assertEqual(response['Content-Disposition'], 'attachment; filename="movimentacoes.csv"')
        lines = self.csv_lines(response)
        self.assertEqual(lines[0], 'Data;Tipo;Produto;Quantidade;Fornecedor;Descrição')
        self.assertEqual(len(lines), 3)
        newest = timezone.localtime(self.new_outflow.created_at).strftime('%d/%m/%Y %H:%M')
        self.assertEqual(lines[1], f'{newest};Saída;Notebook Pro;1;;Venda São Paulo')
        self.assertTrue(lines[2].endswith(';Entrada;Notebook Pro;7;Distribuidora São João;Compra inicial'))
        self.assertNotIn('Mouse', response.content.decode('utf-8'))

    def test_csv_exports_all_rows_without_pagination(self):
        for _ in range(12):
            self.inflow(self.notebook, 1)

        lines = self.csv_lines(self.client.get(reverse('report_movements_csv')))

        self.assertEqual(len(lines), 1 + 16)


class IdleProductReportTests(ReportFixtureMixin, TestCase):

    def setUp(self):
        super().setUp()
        self.login_admin()
        self.url = reverse('report_idle_products')
        self.recent = self.make_product('Recente', quantity=3)
        self.old = self.make_product('Antigo', quantity=4)
        self.never = self.make_product('Nunca Vendido')
        self.outflow(self.recent, 1, days_ago=2)
        self.old_outflow = self.outflow(self.old, 1, days_ago=45)

    def titles(self, params=None):
        response = self.client.get(self.url, params or {})
        self.assertEqual(response.status_code, 200)
        return [p.title for p in response.context['products']]

    def test_default_30_days(self):
        self.assertEqual(self.titles(), ['Antigo', 'Nunca Vendido'])
        self.assertEqual([p.title for p in reports.get_idle_products()], ['Antigo', 'Nunca Vendido'])

    def test_days_parameter_changes_cutoff(self):
        self.assertEqual(self.titles({'days': 60}), ['Nunca Vendido'])
        self.assertEqual(self.titles({'days': 1}), ['Antigo', 'Nunca Vendido', 'Recente'])

    def test_invalid_days_fall_back_to_30(self):
        for value in ('abc', '0', '-5'):
            with self.subTest(days=value):
                self.assertEqual(self.titles({'days': value}), ['Antigo', 'Nunca Vendido'])

    def test_last_outflow_annotation(self):
        response = self.client.get(self.url)
        products = {p.title: p for p in response.context['products']}

        self.assertEqual(products['Antigo'].last_outflow, self.old_outflow.created_at)
        self.assertIsNone(products['Nunca Vendido'].last_outflow)

    def test_pagination(self):
        for index in range(10):
            self.make_product(f'Extra {index:02d}')

        self.assertEqual(len(self.titles()), 10)
        self.assertEqual(len(self.titles({'page': 2})), 2)

    def test_csv_export(self):
        response = self.client.get(reverse('report_idle_products_csv'), {'days': 30})

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response['Content-Type'], 'text/csv; charset=utf-8')
        self.assertEqual(response['Content-Disposition'], 'attachment; filename="produtos_parados.csv"')
        lines = self.csv_lines(response)
        last = timezone.localtime(self.old_outflow.created_at).strftime('%d/%m/%Y %H:%M')
        self.assertEqual(lines, [
            'Produto;Estoque atual;Estoque mínimo;Última saída',
            f'Antigo;4;5;{last}',
            'Nunca Vendido;0;5;—',
        ])

    def test_csv_respects_days_filter(self):
        lines = self.csv_lines(self.client.get(reverse('report_idle_products_csv'), {'days': 60}))

        self.assertEqual(lines[1:], ['Nunca Vendido;0;5;—'])


class ABCReportTests(ReportFixtureMixin, TestCase):

    def setUp(self):
        super().setUp()
        self.login_admin()
        # Total sold = 1000: A = 700 (70%), B = 200 (90% cum.), C = 100 (100% cum.).
        product_a = self.make_product('Produto Ação', selling_price='100.00')
        product_b = self.make_product('Produto B', selling_price='50.00')
        product_c = self.make_product('Produto C', selling_price='25.00')
        self.make_product('Sem Venda', selling_price='999.00')
        self.outflow(product_a, 4)
        self.outflow(product_a, 3)
        self.outflow(product_b, 4)
        self.outflow(product_c, 4)

    def test_ranking_values_and_classes(self):
        rows = reports.get_abc_curve()

        self.assertEqual(
            [(r['position'], r['product'], r['quantity_sold'], r['sold_value'], r['abc_class']) for r in rows],
            [
                (1, 'Produto Ação', 7, Decimal('700.00'), 'A'),
                (2, 'Produto B', 4, Decimal('200.00'), 'B'),
                (3, 'Produto C', 4, Decimal('100.00'), 'C'),
            ],
        )
        self.assertEqual([r['percent'] for r in rows], [Decimal('70'), Decimal('20'), Decimal('10')])
        self.assertEqual([r['cumulative_percent'] for r in rows], [Decimal('70'), Decimal('90'), Decimal('100')])

    def test_classification_limits(self):
        self.assertEqual(reports.classify_abc(Decimal('80')), 'A')
        self.assertEqual(reports.classify_abc(Decimal('80.01')), 'B')
        self.assertEqual(reports.classify_abc(Decimal('95')), 'B')
        self.assertEqual(reports.classify_abc(Decimal('95.01')), 'C')

    def test_page_renders_pt_br_formatting(self):
        response = self.client.get(reverse('report_abc'))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.context['rows']), 3)
        self.assertContains(response, 'R$ 700,00')
        self.assertContains(response, 'R$ 1.000,00')
        self.assertContains(response, '70,0%')
        self.assertContains(response, '90,0%')
        self.assertNotContains(response, 'Sem Venda')

    def test_brl_format_with_thousands(self):
        self.assertEqual(reports.format_brl(Decimal('1234.5')), 'R$ 1.234,50')
        self.assertEqual(reports.format_brl(Decimal('1234567.891')), 'R$ 1.234.567,89')

    def test_csv_export(self):
        response = self.client.get(reverse('report_abc_csv'))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response['Content-Type'], 'text/csv; charset=utf-8')
        self.assertEqual(response['Content-Disposition'], 'attachment; filename="curva_abc.csv"')
        self.assertEqual(self.csv_lines(response), [
            'Posição;Produto;Quantidade vendida;Valor vendido;% do total;% acumulado;Classe',
            '1;Produto Ação;7;700,00;70,0;70,0;A',
            '2;Produto B;4;200,00;20,0;90,0;B',
            '3;Produto C;4;100,00;10,0;100,0;C',
        ])


class DashboardAlertTests(ReportFixtureMixin, TestCase):

    LABELS = ('Ruptura de estoque', 'Estoque crítico', 'Produtos parados (30 dias)')

    def setUp(self):
        super().setUp()
        self.make_product('Esgotado', quantity=0)
        self.make_product('Negativo', quantity=-1)
        self.make_product('Crítico', quantity=2)
        self.make_product('Crítico Custom', quantity=8, min_stock=10)
        self.make_product('No Limite', quantity=5)
        healthy = self.make_product('Saudável', quantity=20)
        self.outflow(healthy, 1, days_ago=3)

    def test_alert_counts_reflect_database(self):
        alerts = reports.get_stock_alerts()

        self.assertEqual(alerts['rupture_count'], 2)
        self.assertEqual(alerts['critical_count'], 2)
        # All products except the recently sold one.
        self.assertEqual(alerts['idle_count'], 5)

    def test_home_shows_cards_for_product_viewer(self):
        create_user('estoque', 'products.view_product')
        self.client.login(username='estoque', password=TEST_PASSWORD)

        response = self.client.get(reverse('home'))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context['stock_alerts']['rupture_count'], 2)
        self.assertEqual(response.context['stock_alerts']['critical_count'], 2)
        self.assertEqual(response.context['stock_alerts']['idle_count'], 5)
        for label in self.LABELS:
            self.assertContains(response, label)
        self.assertContains(response, reverse('report_idle_products'))

    def test_home_hides_cards_without_permission(self):
        create_user('sem_perm')
        self.client.login(username='sem_perm', password=TEST_PASSWORD)

        response = self.client.get(reverse('home'))

        self.assertEqual(response.status_code, 200)
        for label in self.LABELS:
            self.assertNotContains(response, label)
