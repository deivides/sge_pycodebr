from django.core.exceptions import ValidationError
from django.db import models
from products.models import Product


def insufficient_stock_message(product):
    return (
        f'Não é possível registrar a saída: estoque insuficiente para o produto '
        f'"{product.title}" (disponível: {product.quantity} unidades).'
    )


def validate_stock(product, quantity):
    """Raise a ValidationError on 'quantity' if it exceeds the product's stock."""
    if product is not None and quantity is not None and quantity > product.quantity:
        raise ValidationError({'quantity': insufficient_stock_message(product)})


class Outflow(models.Model):
    product = models.ForeignKey(Product, on_delete=models.PROTECT, related_name='outflows')
    quantity = models.IntegerField()
    description = models.TextField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return str(self.product)

    def clean(self):
        super().clean()
        # Only new outflows move stock (see signals.py); an existing one was
        # already deducted, so re-checking it against current stock is wrong.
        if self._state.adding and self.product_id is not None:
            validate_stock(self.product, self.quantity)
