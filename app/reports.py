"""Reports (Sprint 4 / RF-04) and dashboard stock alerts (RF-05).

Report logic lives in small helpers so the HTML pages, the CSV exports and
the dashboard share a single definition of each metric.
"""
import csv
import heapq
from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal

from django.contrib.auth.mixins import LoginRequiredMixin, PermissionRequiredMixin
from django.db.models import DecimalField, Exists, F, Max, OuterRef, Sum
from django.http import HttpResponse
from django.urls import reverse
from django.utils import timezone
from django.views import View
from django.views.generic import ListView

from inflows.models import Inflow
from outflows.models import Outflow
from products.models import Product

DEFAULT_IDLE_DAYS = 30
MOVEMENT_TYPES = ('inflow', 'outflow')
ABC_LIMIT_A = Decimal('80')
ABC_LIMIT_B = Decimal('95')
EMPTY = '—'


# ---------------------------------------------------------------------------
# Formatting helpers (locale-independent, pt-BR output)
# ---------------------------------------------------------------------------

def format_brl(value):
    """Decimal('1234.5') -> 'R$ 1.234,50'."""
    text = f'{Decimal(value):,.2f}'.replace(',', '_').replace('.', ',').replace('_', '.')
    return f'R$ {text}'


def format_decimal_csv(value, places=2):
    """Decimal('1234.5') -> '1234,50' (no thousands separator, for spreadsheets)."""
    return f'{Decimal(value):.{places}f}'.replace('.', ',')


def format_percent(value):
    """Decimal('12.345') -> '12,3%'."""
    return f'{format_decimal_csv(value, 1)}%'


def format_datetime(value):
    return timezone.localtime(value).strftime('%d/%m/%Y %H:%M') if value else EMPTY


def parse_date(value):
    """'YYYY-MM-DD' -> date; anything else -> None (filter ignored)."""
    try:
        return datetime.strptime((value or '').strip(), '%Y-%m-%d').date()
    except ValueError:
        return None


def parse_days(value, default=DEFAULT_IDLE_DAYS):
    """Positive integer from the querystring, falling back to the default."""
    try:
        days = int(value)
    except (TypeError, ValueError):
        return default
    return days if days > 0 else default


def csv_response(filename, header, rows):
    """CSV attachment with UTF-8 BOM and ';' delimiter, so Excel (pt-BR) opens it correctly."""
    response = HttpResponse(content_type='text/csv; charset=utf-8')
    response['Content-Disposition'] = f'attachment; filename="{filename}"'
    response.write('\ufeff')
    writer = csv.writer(response, delimiter=';')
    writer.writerow(header)
    writer.writerows(rows)
    return response


# ---------------------------------------------------------------------------
# Movements (inflows + outflows)
# ---------------------------------------------------------------------------

@dataclass
class Movement:
    kind: str
    created_at: datetime
    product: str
    quantity: int
    supplier: str
    description: str

    @property
    def kind_label(self):
        return 'Entrada' if self.kind == 'inflow' else 'Saída'

    @property
    def detail(self):
        return ' · '.join(part for part in (self.supplier, self.description) if part)


def get_movement_filters(params):
    movement_type = params.get('type', '')
    return {
        'start': parse_date(params.get('start')),
        'end': parse_date(params.get('end')),
        'product': (params.get('product') or '').strip(),
        'type': movement_type if movement_type in MOVEMENT_TYPES else '',
    }


def _filter_movements(queryset, filters):
    if filters['start']:
        queryset = queryset.filter(created_at__date__gte=filters['start'])
    if filters['end']:
        queryset = queryset.filter(created_at__date__lte=filters['end'])
    if filters['product']:
        queryset = queryset.filter(product__title__icontains=filters['product'])
    return queryset.order_by('-created_at', '-id')


def get_movements(filters):
    """Inflows and outflows matching the filters, newest first."""
    streams = []
    if filters['type'] in ('', 'inflow'):
        inflows = _filter_movements(Inflow.objects.select_related('product', 'supplier'), filters)
        streams.append(
            Movement('inflow', i.created_at, i.product.title, i.quantity, i.supplier.name, i.description or '')
            for i in inflows
        )
    if filters['type'] in ('', 'outflow'):
        outflows = _filter_movements(Outflow.objects.select_related('product'), filters)
        streams.append(
            Movement('outflow', o.created_at, o.product.title, o.quantity, '', o.description or '')
            for o in outflows
        )
    # Each stream is already ordered by -created_at, so a merge keeps the global order.
    return list(heapq.merge(*streams, key=lambda m: m.created_at, reverse=True))


# ---------------------------------------------------------------------------
# Idle products
# ---------------------------------------------------------------------------

def get_idle_products(days=DEFAULT_IDLE_DAYS):
    """Products with no outflow in the last `days` days (never-sold products included)."""
    cutoff = timezone.now() - timedelta(days=days)
    recent_outflows = Outflow.objects.filter(product=OuterRef('pk'), created_at__gte=cutoff)
    return (
        Product.objects.select_related('category')
        .annotate(last_outflow=Max('outflows__created_at'))
        .filter(~Exists(recent_outflows))
        .order_by('title', 'id')
    )


# ---------------------------------------------------------------------------
# ABC curve
# ---------------------------------------------------------------------------

def classify_abc(cumulative_percent):
    if cumulative_percent <= ABC_LIMIT_A:
        return 'A'
    if cumulative_percent <= ABC_LIMIT_B:
        return 'B'
    return 'C'


def get_abc_curve():
    """All-time sales value per product ranked descending, with % share and A/B/C class."""
    sold_value = Sum(
        F('quantity') * F('product__selling_price'),
        output_field=DecimalField(max_digits=30, decimal_places=2),
    )
    totals = list(
        Outflow.objects.order_by()
        .values('product_id', 'product__title')
        .annotate(quantity_sold=Sum('quantity'), sold_value=sold_value)
        .filter(sold_value__gt=0)
        .order_by('-sold_value', 'product__title')
    )
    grand_total = sum((Decimal(row['sold_value']) for row in totals), Decimal('0'))

    rows = []
    cumulative = Decimal('0')
    for position, row in enumerate(totals, start=1):
        value = Decimal(row['sold_value'])
        percent = value * 100 / grand_total
        cumulative += percent
        rows.append({
            'position': position,
            'product_id': row['product_id'],
            'product': row['product__title'],
            'quantity_sold': row['quantity_sold'],
            'sold_value': value,
            'percent': percent,
            'cumulative_percent': cumulative,
            'abc_class': classify_abc(cumulative),
            'sold_value_display': format_brl(value),
            'percent_display': format_percent(percent),
            'cumulative_percent_display': format_percent(cumulative),
        })
    return rows


# ---------------------------------------------------------------------------
# Dashboard alerts
# ---------------------------------------------------------------------------

def get_stock_alerts():
    return {
        'rupture_count': Product.objects.filter(quantity__lte=0).count(),
        'critical_count': Product.objects.filter(quantity__gt=0, quantity__lt=F('min_stock')).count(),
        'idle_count': get_idle_products(DEFAULT_IDLE_DAYS).count(),
        'idle_days': DEFAULT_IDLE_DAYS,
    }


# ---------------------------------------------------------------------------
# Views
# ---------------------------------------------------------------------------

class ReportPageView(LoginRequiredMixin, PermissionRequiredMixin, ListView):
    """Paginated report page; subclasses set csv_url_name and build the rows."""
    paginate_by = 10
    csv_url_name = None

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        params = self.request.GET.copy()
        params.pop('page', None)
        query = params.urlencode()
        context['csv_url'] = reverse(self.csv_url_name) + (f'?{query}' if query else '')
        return context


class MovementReportView(ReportPageView):
    template_name = 'report_movements.html'
    context_object_name = 'movements'
    permission_required = 'outflows.view_outflow'
    csv_url_name = 'report_movements_csv'

    def get_queryset(self):
        self.filters = get_movement_filters(self.request.GET)
        return get_movements(self.filters)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['filters'] = self.filters
        return context


class MovementReportCSVView(LoginRequiredMixin, PermissionRequiredMixin, View):
    permission_required = 'outflows.view_outflow'

    def get(self, request):
        movements = get_movements(get_movement_filters(request.GET))
        return csv_response(
            'movimentacoes.csv',
            ['Data', 'Tipo', 'Produto', 'Quantidade', 'Fornecedor', 'Descrição'],
            (
                [format_datetime(m.created_at), m.kind_label, m.product, m.quantity, m.supplier, m.description]
                for m in movements
            ),
        )


class IdleProductReportView(ReportPageView):
    template_name = 'report_idle_products.html'
    context_object_name = 'products'
    permission_required = 'products.view_product'
    csv_url_name = 'report_idle_products_csv'

    def get_queryset(self):
        self.days = parse_days(self.request.GET.get('days'))
        return get_idle_products(self.days)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['days'] = self.days
        return context


class IdleProductReportCSVView(LoginRequiredMixin, PermissionRequiredMixin, View):
    permission_required = 'products.view_product'

    def get(self, request):
        products = get_idle_products(parse_days(request.GET.get('days')))
        return csv_response(
            'produtos_parados.csv',
            ['Produto', 'Estoque atual', 'Estoque mínimo', 'Última saída'],
            (
                [p.title, p.quantity, p.min_stock, format_datetime(p.last_outflow)]
                for p in products
            ),
        )


class ABCReportView(ReportPageView):
    template_name = 'report_abc.html'
    context_object_name = 'rows'
    permission_required = 'outflows.view_outflow'
    csv_url_name = 'report_abc_csv'

    def get_queryset(self):
        return get_abc_curve()

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        rows = self.object_list
        context['total_value_display'] = format_brl(sum((r['sold_value'] for r in rows), Decimal('0')))
        context['class_counts'] = {
            abc_class: sum(1 for r in rows if r['abc_class'] == abc_class) for abc_class in 'ABC'
        }
        return context


class ABCReportCSVView(LoginRequiredMixin, PermissionRequiredMixin, View):
    permission_required = 'outflows.view_outflow'

    def get(self, request):
        return csv_response(
            'curva_abc.csv',
            ['Posição', 'Produto', 'Quantidade vendida', 'Valor vendido', '% do total', '% acumulado', 'Classe'],
            (
                [
                    r['position'], r['product'], r['quantity_sold'], format_decimal_csv(r['sold_value']),
                    format_decimal_csv(r['percent'], 1), format_decimal_csv(r['cumulative_percent'], 1),
                    r['abc_class'],
                ]
                for r in get_abc_curve()
            ),
        )
