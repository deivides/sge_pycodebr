from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers
from outflows.models import Outflow, validate_stock


class OutflowSerializer(serializers.ModelSerializer):

    class Meta:
        model = Outflow
        fields = '__all__'

    def validate(self, attrs):
        attrs = super().validate(attrs)
        if self.instance is None:
            try:
                validate_stock(attrs.get('product'), attrs.get('quantity'))
            except DjangoValidationError as error:
                raise serializers.ValidationError(error.message_dict)
        return attrs
