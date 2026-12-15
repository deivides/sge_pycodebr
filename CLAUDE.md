# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Overview

SGE (Sistema de Gestão de Estoque) is a Django 5.1 inventory management system. The UI, labels, messages and the AI agent's output are in Brazilian Portuguese (`LANGUAGE_CODE = 'pt-br'`); keep new user-facing text in pt-BR.

## Commands

```bash
# Dev full stack (web + Postgres 15); app at http://localhost:8000. Needs a .env (SECRET_KEY required).
# The web container loads .env via env_file and forces DB_HOST=sge_db, so it runs on Postgres.
docker-compose up --build
docker-compose exec sge_web python manage.py seed_groups   # optional: seed_data

# Local run against the dockerized DB: DB_HOST empty (or unset) = SQLite; any non-empty value = Postgres
docker-compose up -d sge_db
DB_HOST=localhost python manage.py migrate
DB_HOST=localhost python manage.py runserver

# Lint (config in .flake8: E501 ignored; run from the project root so venv is excluded)
flake8 --extend-exclude venv

# Tests (each domain app, authentication and app have tests.py; CI runs both commands)
python manage.py test
python manage.py test products.tests.SomeTestCase.test_method

# Profiles: Gestor (all domain permissions) and Operador (queries + add movements)
python manage.py seed_groups

# Production stack (gunicorn + Postgres; migrate + seed_groups on start)
cp .env.prod.example .env.prod   # edit values
docker compose --env-file .env.prod -f docker-compose.prod.yml -p sge-prod up -d --build

# Backup Postgres (inside the web container; writes /sge/backups/sge_backup_<timestamp>.dump)
docker compose --env-file .env.prod -f docker-compose.prod.yml -p sge-prod exec sge_web python manage.py backup_db
```

Dependencies: `requirements.txt` (runtime) and `requirements_dev.txt` (flake8). The `anthropic` SDK is required by `app/agent.py`. The `dev` SQLite entry in `DATABASES` is only an alias, not the default connection.

## Architecture

**Project package `app/`** holds settings, root URLs, the dashboard (`views.home` + `metrics.py`), the reports (`reports.py`, Sprint 4), the AI agent, and all shared templates (`app/templates/`: `base.html`, `components/`, `registration/login.html`, report pages).

**Domain apps** — `brands`, `categories`, `suppliers`, `products`, `inflows`, `outflows` — all follow the same layout: `models.py`, `forms.py`, `views.py`, `serializer.py`, `urls.py`, `templates/<model>_<action>.html`. Every app's `urls.py` is included at the root (`''`), so each one defines both:
- HTML CRUD routes (`<plural>/list/`, `create/`, `<pk>/detail/`, `update`, `delete`) using class-based generic views with `LoginRequiredMixin` + `PermissionRequiredMixin` and Django model permissions (`<app>.view_<model>`, etc.).
- REST routes under `api/v1/<plural>/` using DRF generic views. DRF defaults (settings) require JWT auth plus `app.permissions.ViewModelPermissions` (Django model permissions, including `view_<model>` on GET). JWT token endpoints live in `authentication/urls.py` at `api/v1/authentication/token/`.

**Stock quantity is driven by signals.** `Product.quantity` is not editable in `ProductForm`; it changes only via `post_save` handlers in `inflows/signals.py` (adds) and `outflows/signals.py` (subtracts), registered in each app's `AppConfig.ready()`. They fire only on creation, which is why inflows and outflows have no update/delete views. Any new stock movement must go through these models to keep quantities consistent. Since Sprint 1 (see `docs/PRD.md`), outflows cannot exceed available stock: `outflows/models.validate_stock` raises a pt-BR `ValidationError`, enforced by `Outflow.clean()` (new records only), `OutflowForm.clean()` and the outflow serializer (API returns HTTP 400 with the same message); both the HTML create view and the API `perform_create` re-check stock inside `transaction.atomic()` with `select_for_update` on the product row. Tests live in `outflows/tests.py` and `inflows/tests.py` (SQLite ignores row locks; the Postgres behavior is exercised in prod/dev via docker).

**Profiles (permissions).** `app/management/commands/seed_groups.py` (discovered because `app` is in `INSTALLED_APPS`) creates/resets two Django Groups idempotently: `Gestor` (every permission across the six domain apps) and `Operador` (`view` on all domain models + `inflows.add_inflow` + `outflows.add_outflow`, nothing else). HTML views check permissions through `LoginRequiredMixin` + `PermissionRequiredMixin` (403 for logged-in users without the perm). The API uses `app.permissions.ViewModelPermissions` (subclass of DRF `DjangoModelPermissions`) because stock DRF does not require `view_<model>` on GET; keep API and HTML permission checks aligned. Permission tests for both profiles, anonymous and users without a group live in `app/tests.py`.

**Tests & CI (Sprint 3).** `brands/tests.py`, `categories/tests.py`, `suppliers/tests.py`, `products/tests.py`, `inflows/tests.py` and `outflows/tests.py` cover the API through real JWT tokens (401 without token, 403 without permission, CRUD per app; inflows/outflows have no update/delete routes), forms and list filters; `authentication/tests.py` covers token obtain/refresh and `app/tests.py` the seed_groups + profile permission matrix. Shared helpers live in `app/testing.py` (`create_user`, `obtain_tokens`, `jwt_client`). `.github/workflows/ci.yml` runs `flake8 --extend-exclude venv` and `python manage.py test` on Python 3.12 on every push/PR, with no `.env` (settings fall back to SQLite when `DB_HOST` is unset). README carries the CI badge.

**Reports & stock alerts (Sprint 4).** `app/reports.py` (views live in `app`, no new Django app) serves `/reports/movements/` (`report_movements`), `/reports/idle-products/` (`report_idle_products`) and `/reports/abc/` (`report_abc`), each with a `/csv/` twin (`*_csv`); templates are `app/templates/report_*.html`, linked from the sidebar "Relatórios" section. Permissions reuse existing codenames: movements and ABC need `outflows.view_outflow`; idle products needs `products.view_product`. Movements merge inflows and outflows newest-first and filter by GET `start`/`end` (`YYYY-MM-DD`, `created_at__date`), `product` (title icontains) and `type` (`inflow`/`outflow`); paginated 10. Idle products are those with no outflow in the last N days (`days` GET, default 30; invalid/non-positive falls back to 30; never-sold products count), via `get_idle_products()`. ABC is all-time `sum(outflow.quantity × selling_price)` per product with sales > 0: classes by cumulative share A ≤ 80%, B ≤ 95%, C remainder; percentages in the CSV omit the `%` sign so Excel reads numbers. CSV exports use stdlib `csv` with `;` delimiter, UTF-8 BOM (`\ufeff`), `Content-Disposition: attachment`, pt-BR headers, dates `dd/mm/yyyy HH:MM` and money with comma decimals. `Product.min_stock` (IntegerField, default 5, migration `products/0002`) feeds the dashboard alert cards in `home.html` (`stock_alerts` from `get_stock_alerts()`: rupture `quantity <= 0`, critical `0 < quantity < min_stock`, idle 30 days), shown only with `products.view_product`; the AI panel is untouched. In `ProductForm`, `min_stock` is optional (empty saves 5) and rejects negatives; the API exposes `min_stock` with the model default but does not reject negatives. Tests: `app/tests_reports.py` plus the `min_stock` cases in `products/tests.py`. `TIME_ZONE` is fixed to `America/Bahia` (ADR-5) in settings.

**API hardening & settings (Sprint 5).** `app/settings.py` reads everything from env via `env_bool`/`env_list`: `SECRET_KEY` is mandatory (pt-BR `ImproperlyConfigured` when missing), `DEBUG` defaults to `False`, `ALLOWED_HOSTS` defaults to `localhost,127.0.0.1`, HTTPS flags (`SECURE_SSL_REDIRECT`, `SESSION_COOKIE_SECURE`, `CSRF_COOKIE_SECURE`, `SECURE_HSTS_*`, `CSRF_TRUSTED_ORIGINS`, `SECURE_PROXY_SSL_HEADER`) come from env and default off; `TIME_ZONE = 'America/Bahia'`. DB selection: empty/unset `DB_HOST` → SQLite; any non-empty `DB_HOST` (including `sge_db` inside Compose) → PostgreSQL. DRF now uses `PageNumberPagination` with `PAGE_SIZE = 10` (lists return `{count, next, previous, results}`), `AnonRateThrottle`/`UserRateThrottle` with rates from `THROTTLE_ANON_RATE` (60/min) and `THROTTLE_USER_RATE` (300/min), and `app.exceptions.drf_exception_handler`: status/headers unchanged, every error payload has `detail` + `code` (`invalid`, `not_authenticated`, `token_not_valid`, `permission_denied`, `not_found`, `throttled`, ...), serializer field errors stay at top level with `detail: 'Erro de validação.'`, and 429 adds pt-BR `detail`, `retry_after` (int) and keeps `Retry-After`. Throttling uses Django's per-process cache (LocMem by default), so behind gunicorn the effective limit is per worker; tests clear the cache (`app/testing.py` `create_user` + `setUp` in API test classes) and live in `app/tests_api_hardening.py`. CI (`.github/workflows/ci.yml`) supplies a dummy `SECRET_KEY` env because there is no `.env` there; no `.env` means SQLite + `DEBUG=False`.

**Deploy & backup (Sprint 5).** `Dockerfile` is pinned to `python:3.11-slim-bookworm` so the apt `postgresql-client` (pg_dump 15) matches the `postgres:15` server — a trixie-based image ships pg_dump 17, whose custom-format archive (1.16) `pg_restore` 15 cannot read (found during Sprint 5 validation). `.dockerignore` excludes `.env*`, `db.sqlite3`, `media`, `backups`. `docker-compose.prod.yml` (services `sge_web`/`sge_db`, isolated with `-p sge-prod`, documented in README) runs `migrate --noinput && seed_groups && gunicorn app.wsgi:application` (gunicorn in `requirements.txt`), reads `.env.prod` via `env_file` + `--env-file` for `${DB_*}` interpolation, forces `DB_HOST=sge_db`, has healthchecks (web healthcheck sends `X-Forwarded-Proto: https` and needs `127.0.0.1` in `ALLOWED_HOSTS`) and named volumes `postgres_data_prod` + `backups_prod` (`/sge/backups`); `.env.prod.example` keeps `SECURE_SSL_REDIRECT`/secure cookies `False` for plain-HTTP test deploys with comments to enable behind TLS. The dev `docker-compose.yml` loads `.env` via `env_file` and forces `DB_HOST=sge_db`. `app/management/commands/backup_db.py` (`backup_db`, `--output`, `--database`, `BACKUP_DIR`/`PG_DUMP` env, password via `PGPASSWORD`, helper `build_pg_dump_command`) runs `pg_dump -Fc` and refuses non-Postgres engines with a pt-BR `CommandError`; restore into an empty DB with `createdb` + `pg_restore --no-owner` (README "Backup & restore"). Tests: `app/tests_backup.py`. Validated in Sprint 5 by actually deploying the prod compose stack (Postgres, DEBUG False, America/Bahia), hitting 429 (anon + user) and restoring a dump into an empty database with identical row counts.

**AI insights (`app/agent.py`).** `agent_insights` (`/agent/insights/`, GET = cached, POST = refresh) builds a bounded JSON snapshot of products, inflows and — only if the user has `outflows.view_outflow` — sales, sends it to Claude with a JSON-schema structured output, and returns the result to the panel in `components/_agent_panel.html`. Results are cached per scope (`stock`/`sales`) for 30 min with a 60 s refresh cooldown using Django's default cache. Requires `ANTHROPIC_API_KEY`; failures are raised as `AgentError` with a pt-BR message and returned as HTTP 503.

## Frontend

Templates use Tailwind CSS v4 via the pinned browser CDN build (`@tailwindcss/browser` in `base.html`) — there is no Node build step — plus Bootstrap Icons (`bi bi-*`). The README reflects the Tailwind dark slate/indigo theme (Bootstrap was replaced).

- Pages extend `base.html` and compose shared partials from `app/templates/components/` via `{% include ... with ... %}` (e.g. `_page_header.html`, `_form_card.html`, `_pagination.html`, `_row_actions.html`); each partial documents its params in a leading `{# ... #}` comment.
- Django form widgets carry `class="form-control"` (set in each `forms.py`); that class is styled by a `@layer components` rule in `base.html`, so keep it on new form widgets.
- Templates gate UI elements with `perms.<app>.<codename>` checks matching the view permissions. Report pages follow the same layout (`_page_header.html`, `_pagination.html`, `_stat_card.html`, GET filter forms) and the sidebar has a "Relatórios" group gated by the same permissions.

## Project agents and MCP

`.claude/agents/` defines `django-tailwind-frontend` (template/Tailwind work, uses context7 docs) and `django-e2e-ux-tester` (drives the running app via the Playwright MCP). `.mcp.json` configures the `context7` and `playwright` MCP servers.
