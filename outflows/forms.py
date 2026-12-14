from django import forms
from django.core.exceptions import ValidationError
from . import models


class OutflowForm(forms.ModelForm):

    class Meta:
        model = models.Outflow
        fields = ['product', 'quantity', 'description']
        widgets = {
            'product': forms.Select(attrs={'class': 'form-control'}),
            'quantity': forms.NumberInput(attrs={'class': 'form-control'}),
            'description': forms.Textarea(attrs={'class': 'form-control', 'rows': 3}),
        }
        labels = {
            'product': 'Produto',
            'quantity': 'Quantidade',
            'description': 'Descrição',
        }

    def clean(self):
        cleaned_data = super().clean()
        try:
            models.validate_stock(cleaned_data.get('product'), cleaned_data.get('quantity'))
        except ValidationError as error:
            # Removes 'quantity' from cleaned_data, so Outflow.clean() (run
            # afterwards by _post_clean) does not report the same error twice.
            self.add_error(None, error)
        return cleaned_data
