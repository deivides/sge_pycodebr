from rest_framework.permissions import DjangoModelPermissions


class ViewModelPermissions(DjangoModelPermissions):
    """DjangoModelPermissions that also requires view_<model> on safe methods.

    Out of the box DRF lets any authenticated user GET a model endpoint; the
    HTML views require <app>.view_<model>. Requiring the view permission here
    keeps the API aligned with the Gestor/Operador profiles.
    """

    perms_map = {
        'GET': ['%(app_label)s.view_%(model_name)s'],
        'OPTIONS': [],
        'HEAD': [],
        'POST': ['%(app_label)s.add_%(model_name)s'],
        'PUT': ['%(app_label)s.change_%(model_name)s'],
        'PATCH': ['%(app_label)s.change_%(model_name)s'],
        'DELETE': ['%(app_label)s.delete_%(model_name)s'],
    }
