from rest_framework import generics
from rest_framework.exceptions import ValidationError as APIValidationError
from django.contrib.auth.mixins import LoginRequiredMixin, PermissionRequiredMixin
from django.core.exceptions import ValidationError
from django.db import transaction
from django.urls import reverse_lazy
from django.views.generic import ListView, CreateView, DetailView
from app import metrics
from products.models import Product
from . import models, forms, serializer


def lock_product(product_id):
    """Return the product row locked for update; call inside transaction.atomic()."""
    return Product.objects.select_for_update().get(pk=product_id)


class OutflowListView(LoginRequiredMixin, PermissionRequiredMixin, ListView):
    model = models.Outflow
    template_name = 'outflow_list.html'
    context_object_name = 'outflows'
    paginate_by = 10
    permission_required = 'outflows.view_outflow'

    def get_queryset(self):
        queryset = super().get_queryset()
        product = self.request.GET.get('product')

        if product:
            queryset = queryset.filter(product__title__icontains=product)

        return queryset

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['sales_metrics'] = metrics.get_sales_metrics()
        return context


class OutflowCreateView(LoginRequiredMixin, PermissionRequiredMixin, CreateView):
    model = models.Outflow
    template_name = 'outflow_create.html'
    form_class = forms.OutflowForm
    success_url = reverse_lazy('outflow_list')
    permission_required = 'outflows.add_outflow'

    def form_valid(self, form):
        # Lock the product row and re-check stock against its current value so
        # concurrent outflows cannot drive the quantity negative. The post_save
        # signal then deducts from this locked instance.
        with transaction.atomic():
            product = lock_product(form.instance.product_id)
            try:
                models.validate_stock(product, form.instance.quantity)
            except ValidationError as error:
                form.add_error(None, error)
                return self.form_invalid(form)
            form.instance.product = product
            return super().form_valid(form)


class OutflowDetailView(LoginRequiredMixin, PermissionRequiredMixin, DetailView):
    model = models.Outflow
    template_name = 'outflow_detail.html'
    permission_required = 'outflows.view_outflow'


class OutflowCreateListAPIView(generics.ListCreateAPIView):
    queryset = models.Outflow.objects.all()
    serializer_class = serializer.OutflowSerializer

    def perform_create(self, serializer):
        # Same locking re-check as OutflowCreateView.form_valid.
        with transaction.atomic():
            product = lock_product(serializer.validated_data['product'].pk)
            try:
                models.validate_stock(product, serializer.validated_data['quantity'])
            except ValidationError as error:
                raise APIValidationError(error.message_dict)
            serializer.save(product=product)


class OutflowRetrieveAPIView(generics.RetrieveAPIView):
    queryset = models.Outflow.objects.all()
    serializer_class = serializer.OutflowSerializer
