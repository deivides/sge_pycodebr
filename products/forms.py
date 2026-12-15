from django import forms
from . import models

MIN_STOCK_DEFAULT = models.Product._meta.get_field('min_stock').default


class ProductForm(forms.ModelForm):
    # Optional: left empty it falls back to the model default (5).
    min_stock = forms.IntegerField(
        label='Estoque Mínimo',
        required=False,
        min_value=0,
        widget=forms.NumberInput(attrs={'class': 'form-control', 'min': 0}),
        help_text=f'Abaixo deste valor o produto é considerado crítico (padrão: {MIN_STOCK_DEFAULT}).',
    )

    class Meta:
        model = models.Product
        fields = ['title', 'category', 'brand', 'description', 'serie_number', 'cost_price', 'selling_price', 'min_stock']
        widgets = {
            'title': forms.TextInput(attrs={'class': 'form-control'}),
            'category': forms.Select(attrs={'class': 'form-control'}),
            'brand': forms.Select(attrs={'class': 'form-control'}),
            'description': forms.Textarea(attrs={'class': 'form-control', 'rows': 3}),
            'serie_number': forms.TextInput(attrs={'class': 'form-control'}),
            'cost_price': forms.NumberInput(attrs={'class': 'form-control'}),
            'selling_price': forms.NumberInput(attrs={'class': 'form-control'}),
        }
        labels = {
            'title': 'Título',
            'category': 'Categoria',
            'brand': 'Marca',
            'description': 'Descrição',
            'serie_number': 'Número de Série',
            'cost_price': 'Preço de Custo',
            'selling_price': 'Preço de Venda',
        }

    def clean_min_stock(self):
        value = self.cleaned_data.get('min_stock')
        return MIN_STOCK_DEFAULT if value is None else value
