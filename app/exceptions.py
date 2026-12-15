"""Consistent DRF error payloads (Sprint 5, RF-06).

Every API error handled by DRF carries at least ``detail`` and ``code``.
Existing contracts are preserved: status codes and headers (including
``Retry-After``) are untouched, and serializer field errors stay as top-level
keys (e.g. ``{"quantity": ["..."], "detail": "Erro de validação.", "code": "invalid"}``).
"""
from django.core.exceptions import PermissionDenied as DjangoPermissionDenied
from django.http import Http404
from rest_framework import exceptions, status
from rest_framework.views import exception_handler

VALIDATION_DETAIL = 'Erro de validação.'
GENERIC_DETAIL = 'Não foi possível processar a requisição.'


def drf_exception_handler(exc, context):
    response = exception_handler(exc, context)
    if response is None:
        # Not a DRF-handled error: keep Django's default behavior.
        return None

    # DRF's handler converts Django's Http404/PermissionDenied internally; mirror it for the code.
    if isinstance(exc, Http404):
        exc = exceptions.NotFound()
    elif isinstance(exc, DjangoPermissionDenied):
        exc = exceptions.PermissionDenied()
    code = getattr(exc, 'default_code', 'error')

    if isinstance(response.data, dict):
        data = dict(response.data)
        if 'detail' not in data:
            if response.status_code == status.HTTP_400_BAD_REQUEST:
                data['detail'] = VALIDATION_DETAIL
            else:
                data['detail'] = GENERIC_DETAIL
        data.setdefault('code', code)
        if isinstance(exc, exceptions.Throttled) and exc.wait is not None:
            wait = int(exc.wait)
            data['detail'] = f'Limite de requisições excedido. Tente novamente em {wait} segundos.'
            data.setdefault('retry_after', wait)
    else:
        data = {'detail': response.data, 'code': code}

    response.data = data
    return response
