from django.contrib.auth.models import Group, Permission
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

# Apps whose permissions make up the product profiles. Auth/admin permissions
# are intentionally left out: profiles control SGE features, not Django admin.
DOMAIN_APPS = (
    'brands',
    'categories',
    'suppliers',
    'products',
    'inflows',
    'outflows',
)

# Operador: queries on every domain model plus registering stock movements.
# No add/change/delete on products, brands, categories or suppliers.
OPERATOR_PERMISSIONS = (
    'brands.view_brand',
    'categories.view_category',
    'suppliers.view_supplier',
    'products.view_product',
    'inflows.view_inflow',
    'inflows.add_inflow',
    'outflows.view_outflow',
    'outflows.add_outflow',
)


class Command(BaseCommand):
    help = (
        'Cria/atualiza os grupos Gestor (acesso total) e Operador '
        '(consulta + movimentações) com suas permissões (idempotente).'
    )

    @transaction.atomic
    def handle(self, *args, **options):
        domain_permissions = list(
            Permission.objects.filter(content_type__app_label__in=DOMAIN_APPS)
            .select_related('content_type')
        )
        by_name = {
            f'{perm.content_type.app_label}.{perm.codename}': perm
            for perm in domain_permissions
        }
        missing = [name for name in OPERATOR_PERMISSIONS if name not in by_name]
        if missing:
            raise CommandError(
                f'Permissões não encontradas: {", ".join(missing)}. '
                'Rode "python manage.py migrate" antes do seed_groups.'
            )

        profiles = {
            'Gestor': domain_permissions,
            'Operador': [by_name[name] for name in OPERATOR_PERMISSIONS],
        }

        for name, permissions in profiles.items():
            group, created = Group.objects.get_or_create(name=name)
            # set() (not add) keeps the profile canonical: removes drifted perms.
            group.permissions.set(permissions)
            action = 'criado' if created else 'atualizado'
            self.stdout.write(
                f'Grupo {name} {action} com {len(permissions)} permissão(ões).'
            )

        self.stdout.write(self.style.SUCCESS('Perfis Gestor e Operador prontos.'))
