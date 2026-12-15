"""Dump the PostgreSQL database configured in Django settings with pg_dump (-Fc).

Usage:
    python manage.py backup_db                      # BACKUP_DIR/sge_backup_<timestamp>.dump
    python manage.py backup_db --output /tmp/x.dump

Restore with pg_restore (see README, "Backup & restore").
"""
import os
import subprocess
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import connections
from django.utils import timezone


def default_backup_dir():
    return Path(os.getenv('BACKUP_DIR') or settings.BASE_DIR / 'backups')


def default_output_path():
    stamp = timezone.localtime().strftime('%Y%m%d_%H%M%S')
    return default_backup_dir() / f'sge_backup_{stamp}.dump'


def build_pg_dump_command(db_settings, output_path, pg_dump='pg_dump'):
    """Return the pg_dump argv (custom format) for a Django DATABASES entry."""
    return [
        pg_dump,
        '-Fc',
        '--host', str(db_settings.get('HOST') or 'localhost'),
        '--port', str(db_settings.get('PORT') or '5432'),
        '--username', str(db_settings.get('USER') or 'postgres'),
        '--dbname', str(db_settings['NAME']),
        '--file', str(output_path),
    ]


class Command(BaseCommand):
    help = 'Gera um backup do banco PostgreSQL com pg_dump (formato custom, -Fc).'

    def add_arguments(self, parser):
        parser.add_argument(
            '--output',
            help='Caminho do arquivo de saída (padrão: BACKUP_DIR/sge_backup_<data_hora>.dump).',
        )
        parser.add_argument(
            '--database', default='default',
            help='Alias do banco em settings.DATABASES (padrão: default).',
        )

    def handle(self, *args, **options):
        db_settings = connections[options['database']].settings_dict
        engine = db_settings['ENGINE']
        if 'postgresql' not in engine:
            raise CommandError(
                'O backup só é suportado para PostgreSQL '
                f'(banco atual: {engine.rsplit(".", 1)[-1]}).'
            )

        output_path = Path(options['output']) if options['output'] else default_output_path()
        output_path.parent.mkdir(parents=True, exist_ok=True)

        argv = build_pg_dump_command(db_settings, output_path, pg_dump=os.getenv('PG_DUMP') or 'pg_dump')
        env = {**os.environ, 'PGPASSWORD': str(db_settings.get('PASSWORD') or '')}

        try:
            result = subprocess.run(argv, env=env, capture_output=True, text=True)
        except FileNotFoundError:
            raise CommandError(
                f'Executável "{argv[0]}" não encontrado. Instale o cliente do PostgreSQL '
                '(postgresql-client) ou defina a variável PG_DUMP.'
            )

        if result.returncode != 0:
            raise CommandError(f'Falha no pg_dump (código {result.returncode}): {result.stderr.strip()}')

        self.stdout.write(self.style.SUCCESS(f'Backup gerado com sucesso em: {output_path}'))
