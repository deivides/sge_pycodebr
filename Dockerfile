# Pinned to bookworm so the apt postgresql-client matches the postgres:15 server
# (trixie ships pg_dump 17, whose custom-format archives pg_restore 15 cannot read).
FROM python:3.11-slim-bookworm

WORKDIR /sge

ENV PYTHONDONTWRITEBYTECODE 1
ENV PYTHONUNBUFFERED 1

RUN apt-get update \
    && apt-get install -y --no-install-recommends postgresql-client \
    && rm -rf /var/lib/apt/lists/*

COPY . .

RUN pip install --upgrade pip
RUN pip install -r requirements.txt

EXPOSE 8000

CMD python manage.py migrate && python manage.py runserver 0.0.0.0:8000
