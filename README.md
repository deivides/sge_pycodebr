[![CI](https://github.com/deivides/sge_pycodebr/actions/workflows/ci.yml/badge.svg)](https://github.com/deivides/sge_pycodebr/actions/workflows/ci.yml)

# 📦 SGE — Sistema de Gestão de Estoque

Inventory management system built with **Django 5.1**, **Django REST Framework** and **SimpleJWT**.
The UI uses **Tailwind CSS v4** (pinned browser CDN build, no Node build step) with **Bootstrap Icons**
and a dark slate/indigo theme. The UI and messages are in Brazilian Portuguese (pt-BR);
`TIME_ZONE` is fixed to `America/Bahia`.

---

## 🚀 Features

- **Catalog & stock** — brands, categories, suppliers, products, inflows (entradas) and outflows (saídas).
  Stock quantity changes only through inflow/outflow signals; outflows can never exceed available stock.
- **Profiles** — `Gestor` (full access) and `Operador` (queries + register inflows/outflows),
  created idempotently with `python manage.py seed_groups`.
- **Reports with CSV export** — movements (period/product/type filters), idle products and ABC curve.
- **Dashboard alerts** — rupture, critical (below per-product `min_stock`, default 5) and idle products.
- **AI insights panel** — Claude-powered stock/sales insights on the dashboard (requires `ANTHROPIC_API_KEY`).
- **REST API** — JWT auth, model permissions, global pagination, throttling and consistent error payloads.
- **Production stack** — hardened settings by env, gunicorn + Postgres compose, `backup_db` command.

## 📌 Requirements

- **Python 3.12** (CI runs on 3.12; the Docker image uses 3.11)
- **Docker & Docker Compose** (for the Postgres-based setups)
- Dependencies in `requirements.txt` (runtime) and `requirements_dev.txt` (flake8)

---

## ⚙️ Local development

`SECRET_KEY` is **required** — the app refuses to start without it. Start from the template:

```bash
cp .env.example .env   # then set SECRET_KEY (and DEBUG=True for local work)
python -c "from django.core.management.utils import get_random_secret_key as g; print(g())"
```

### A) venv + SQLite (simplest)

With `DB_HOST` empty in `.env`, Django uses `db.sqlite3`.

```bash
python3.12 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
python manage.py migrate
python manage.py seed_data      # optional sample data (brands, categories, suppliers, products)
python manage.py seed_groups    # Gestor / Operador profiles
python manage.py createsuperuser
python manage.py runserver
```

App at http://localhost:8000.

### B) Dev Docker Compose with Postgres

`docker-compose.yml` loads `.env` via `env_file` (the `.env` file is **not** copied into the image)
and forces `DB_HOST=sge_db` inside the web container, so the same `.env` works for option A.
The dev database uses `postgres`/`postgres`, so keep `DB_PASSWORD=postgres` in `.env`.

```bash
docker compose up --build        # web runs migrate + runserver on start
docker compose exec sge_web python manage.py seed_data
docker compose exec sge_web python manage.py seed_groups
docker compose exec sge_web python manage.py createsuperuser
```

To run Django on your machine against the dockerized DB instead:
`docker compose up -d sge_db` and `DB_HOST=localhost python manage.py runserver`.

### Environment variables

| Variable | Default | Description |
|---|---|---|
| `SECRET_KEY` | — (required) | Django secret key; startup fails if missing. |
| `DEBUG` | `False` | Accepts `true/1/yes`. Enable only locally. |
| `ALLOWED_HOSTS` | `localhost,127.0.0.1` | Comma-separated hosts. |
| `DB_HOST` | empty | Empty → SQLite; any value (`sge_db`, `localhost`, …) → PostgreSQL. |
| `DB_PORT` / `DB_NAME` / `DB_USER` / `DB_PASSWORD` | `5432` / `sge` / `postgres` / `postgres` | PostgreSQL connection. |
| `SECURE_SSL_REDIRECT` | `False` | Redirect HTTP → HTTPS (trusts `X-Forwarded-Proto: https` from a proxy). |
| `SESSION_COOKIE_SECURE` / `CSRF_COOKIE_SECURE` | value of `SECURE_SSL_REDIRECT` | Send cookies over HTTPS only. |
| `SECURE_HSTS_SECONDS` | `0` | HSTS max-age (`SECURE_HSTS_INCLUDE_SUBDOMAINS`, `SECURE_HSTS_PRELOAD` also available). |
| `CSRF_TRUSTED_ORIGINS` | empty | Comma-separated origins with scheme, e.g. `https://seu-dominio.com`. |
| `THROTTLE_ANON_RATE` | `60/min` | DRF anonymous rate (per IP). |
| `THROTTLE_USER_RATE` | `300/min` | DRF authenticated rate (per user). |
| `ANTHROPIC_API_KEY` | empty | Enables the AI insights panel. |
| `BACKUP_DIR` / `PG_DUMP` | `<project>/backups` / `pg_dump` | Used by `backup_db`. |

## ✅ Tests & lint

```bash
python manage.py test                                    # full suite (SQLite)
python manage.py test products.tests.SomeTestCase.test_method
flake8 --extend-exclude venv
```

CI (`.github/workflows/ci.yml`) runs flake8 and the test suite on Python 3.12 for every push/PR,
with a dummy `SECRET_KEY` and no `.env` (SQLite).

---

## 🔌 REST API

All endpoints live under `/api/v1/` (`brands/`, `categories/`, `suppliers/`, `products/`,
`inflows/`, `outflows/` plus `<pk>/`; inflows and outflows have no update/delete).
They require a JWT **and** the matching Django model permission (`view_<model>` on GET, `add`, `change`, `delete`).

```bash
# Obtain and refresh tokens
curl -X POST http://localhost:8000/api/v1/authentication/token/ \
     -H "Content-Type: application/json" -d '{"username": "gestor", "password": "..."}'
curl -X POST http://localhost:8000/api/v1/authentication/token/refresh/ \
     -H "Content-Type: application/json" -d '{"refresh": "<refresh>"}'

# Authenticated request
curl http://localhost:8000/api/v1/products/ -H "Authorization: Bearer <access>"
```

**Pagination** — list endpoints return a page-number envelope with 10 items per page (`?page=N`;
an out-of-range page returns 404):

```json
{"count": 12, "next": "http://.../api/v1/brands/?page=2", "previous": null, "results": [ ... ]}
```

**Errors** — every API error carries `detail` and `code`; validation field errors stay as top-level keys:

```json
400 {"name": ["Este campo é obrigatório."], "detail": "Erro de validação.", "code": "invalid"}
401 {"detail": "...", "code": "not_authenticated"}      // or "token_not_valid" for a bad/expired token
403 {"detail": "...", "code": "permission_denied"}
404 {"detail": "...", "code": "not_found"}
429 {"detail": "...", "code": "throttled", "retry_after": 42}
```

**Throttling** — anonymous requests are limited per IP (`THROTTLE_ANON_RATE`, default `60/min`,
which includes the token endpoint) and authenticated requests per user (`THROTTLE_USER_RATE`, default `300/min`).
Throttled responses return HTTP 429 with a `Retry-After` header. Counters use Django's cache
(local-memory, per process — each gunicorn worker keeps its own counters).

## 📊 Reports

| Page | CSV | Permission |
|---|---|---|
| `/reports/movements/` | `/reports/movements/csv/` | `outflows.view_outflow` |
| `/reports/idle-products/?days=30` | `/reports/idle-products/csv/` | `products.view_product` |
| `/reports/abc/` | `/reports/abc/csv/` | `outflows.view_outflow` |

CSV files use `;` as delimiter and a UTF-8 BOM, so they open correctly in Excel.

---

## 🏭 Production deployment

Production uses `docker-compose.prod.yml`: **gunicorn** (2 workers) behind port 8000 and a
Postgres 15 container with a named volume and **no published DB port**.

```bash
cp .env.prod.example .env.prod      # set SECRET_KEY, ALLOWED_HOSTS, DB_PASSWORD, CSRF_TRUSTED_ORIGINS...
docker compose --env-file .env.prod -f docker-compose.prod.yml -p sge-prod up -d --build
docker compose --env-file .env.prod -f docker-compose.prod.yml -p sge-prod exec sge_web python manage.py createsuperuser
```

- `--env-file .env.prod` feeds the `${DB_USER}`/`${DB_PASSWORD}`/`${DB_NAME}` interpolation of the
  Postgres service; `env_file: .env.prod` feeds Django. `DB_HOST` is forced to `sge_db`.
- On every start the web container runs `migrate --noinput` and `seed_groups`, then gunicorn.
- The web healthcheck requests `http://127.0.0.1:8000/login/` (keep `127.0.0.1` in `ALLOWED_HOSTS`);
  the web service starts only after the DB `pg_isready` healthcheck passes.
- Static files: the app currently relies on CDN assets (Tailwind, Bootstrap Icons); put a reverse proxy
  (nginx, Caddy, Traefik) with TLS in front of port 8000.

### 🔒 Security notes

- `DEBUG` defaults to `False`; `SECRET_KEY` has no fallback and must come from the environment.
- `.env`, `.env.prod`, `db.sqlite3`, `media/` and `backups/` are excluded from the Docker image
  (`.dockerignore`) and from git (`.gitignore` for `.env*`/`backups/`).
- Behind HTTPS set `SECURE_SSL_REDIRECT=True`, `SESSION_COOKIE_SECURE=True`, `CSRF_COOKIE_SECURE=True`,
  `CSRF_TRUSTED_ORIGINS=https://your-domain` and raise `SECURE_HSTS_SECONDS` gradually
  (e.g. 3600 → 31536000). The proxy must send `X-Forwarded-Proto: https`.
- HTML views require login + model permissions; the API requires JWT + model permissions; CSRF is enabled.

---

## 💾 Backup & restore

`python manage.py backup_db` dumps the configured PostgreSQL database with `pg_dump -Fc`
(custom format) to `BACKUP_DIR/sge_backup_<YYYYmmdd_HHMMSS>.dump` (default `backups/`), or to `--output PATH`.
It refuses non-PostgreSQL databases. The Docker image ships `postgresql-client`, and the prod
compose stores dumps in the `backups_prod` volume (`/sge/backups`).

```bash
# 1. Create a backup inside the web container
docker compose --env-file .env.prod -f docker-compose.prod.yml -p sge-prod exec sge_web python manage.py backup_db

# 2. Copy it out of the container
docker compose --env-file .env.prod -f docker-compose.prod.yml -p sge-prod cp sge_web:/sge/backups/sge_backup_<timestamp>.dump .
```

Schedule step 1 with cron on the host (e.g. daily) and ship the files off-site.

**Restore into an empty database** (example: a new database `sge_restore` in the same `sge_db` container):

```bash
COMPOSE="docker compose --env-file .env.prod -f docker-compose.prod.yml -p sge-prod"

$COMPOSE exec -T sge_db createdb -U postgres sge_restore
$COMPOSE exec -T sge_db pg_restore -U postgres -d sge_restore --no-owner < sge_backup_<timestamp>.dump

# Verify row counts
$COMPOSE exec -T sge_db psql -U postgres -d sge_restore \
  -c "SELECT (SELECT count(*) FROM products_product) AS products, (SELECT count(*) FROM outflows_outflow) AS outflows;"
```

To replace the live database instead, stop the web service (`$COMPOSE stop sge_web`) and restore with
`pg_restore -U postgres -d sge --clean --if-exists --no-owner`, then start it again. You can also
compare counts with `python manage.py shell -c "from products.models import Product; print(Product.objects.count())"`.
