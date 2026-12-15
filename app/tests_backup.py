"""Sprint 5 (RF-08) tests for the backup_db management command (no live Postgres needed)."""
import subprocess
import tempfile
from io import StringIO
from pathlib import Path
from unittest import mock

from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import SimpleTestCase

from .management.commands import backup_db

PG_SETTINGS = {
    'ENGINE': 'django.db.backends.postgresql_psycopg2',
    'NAME': 'sge',
    'USER': 'postgres',
    'PASSWORD': 'segredo',
    'HOST': 'sge_db',
    'PORT': '5432',
}


def fake_connections(settings_dict):
    connection = mock.Mock(settings_dict=settings_dict)
    return {'default': connection}


class BuildPgDumpCommandTests(SimpleTestCase):

    def test_argv_contains_connection_and_output(self):
        argv = backup_db.build_pg_dump_command(PG_SETTINGS, '/tmp/sge.dump')

        self.assertEqual(argv[0], 'pg_dump')
        self.assertIn('-Fc', argv)
        for flag, value in (
            ('--host', 'sge_db'), ('--port', '5432'), ('--username', 'postgres'),
            ('--dbname', 'sge'), ('--file', '/tmp/sge.dump'),
        ):
            self.assertEqual(argv[argv.index(flag) + 1], value)
        self.assertNotIn('segredo', argv)

    def test_custom_binary(self):
        argv = backup_db.build_pg_dump_command(PG_SETTINGS, 'out.dump', pg_dump='/usr/bin/pg_dump')

        self.assertEqual(argv[0], '/usr/bin/pg_dump')


class BackupCommandTests(SimpleTestCase):

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def test_rejects_sqlite(self):
        sqlite = {'ENGINE': 'django.db.backends.sqlite3', 'NAME': 'db.sqlite3'}
        with mock.patch.object(backup_db, 'connections', fake_connections(sqlite)):
            with self.assertRaisesMessage(
                CommandError, 'O backup só é suportado para PostgreSQL (banco atual: sqlite3).'
            ):
                call_command('backup_db')

    def test_success_creates_missing_directory_and_reports_path(self):
        output = Path(self.tmp.name) / 'nova' / 'pasta' / 'sge.dump'
        completed = subprocess.CompletedProcess(args=[], returncode=0, stdout='', stderr='')
        stdout = StringIO()

        with mock.patch.object(backup_db, 'connections', fake_connections(PG_SETTINGS)), \
                mock.patch.object(backup_db.subprocess, 'run', return_value=completed) as run:
            call_command('backup_db', output=str(output), stdout=stdout)

        self.assertTrue(output.parent.is_dir())
        argv = run.call_args.args[0]
        self.assertIn('-Fc', argv)
        self.assertEqual(argv[argv.index('--file') + 1], str(output))
        self.assertEqual(run.call_args.kwargs['env']['PGPASSWORD'], 'segredo')
        self.assertIn('Backup gerado com sucesso em:', stdout.getvalue())
        self.assertIn(str(output), stdout.getvalue())

    def test_default_output_uses_backup_dir(self):
        completed = subprocess.CompletedProcess(args=[], returncode=0, stdout='', stderr='')
        backup_dir = Path(self.tmp.name) / 'backups'

        with mock.patch.dict('os.environ', {'BACKUP_DIR': str(backup_dir)}), \
                mock.patch.object(backup_db, 'connections', fake_connections(PG_SETTINGS)), \
                mock.patch.object(backup_db.subprocess, 'run', return_value=completed) as run:
            call_command('backup_db', stdout=StringIO())

        argv = run.call_args.args[0]
        output = Path(argv[argv.index('--file') + 1])
        self.assertEqual(output.parent, backup_dir)
        self.assertRegex(output.name, r'^sge_backup_\d{8}_\d{6}\.dump$')
        self.assertTrue(backup_dir.is_dir())

    def test_failure_raises_command_error_with_stderr(self):
        failed = subprocess.CompletedProcess(
            args=[], returncode=1, stdout='', stderr='pg_dump: error: connection refused',
        )

        with mock.patch.object(backup_db, 'connections', fake_connections(PG_SETTINGS)), \
                mock.patch.object(backup_db.subprocess, 'run', return_value=failed):
            with self.assertRaisesMessage(CommandError, 'pg_dump: error: connection refused'):
                call_command('backup_db', output=str(Path(self.tmp.name) / 'sge.dump'))
