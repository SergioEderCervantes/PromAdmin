# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Overview

PromAdmin is a small Django 5.2 project (UI language `es-mx`, timezone `America/Mexico_City`) that tracks graduation-party ticket payments per student. There is no custom frontend: everything is the Django admin, themed with `django-unfold`. Visual overrides live in `static/css/promadmin.css` (loaded through `UNFOLD["STYLES"]`) and `templates/admin/`.

## Commands

```bash
python manage.py runserver          # dev server (uses .venv; set DEBUG=True in .env for dev)
python manage.py makemigrations && python manage.py migrate
python manage.py createsuperuser
python manage.py test tickets
docker compose up --build           # production-like run: entrypoint.sh seeds/migrates the DB in the volume, then gunicorn on :8000
```

No linter is configured.

## Architecture

- `tickets/models.py`: two models. `Alumno` (student: `nombre`, `invitados_min`/`invitados_max` ticket range, `estado` ∈ pendiente / al_corriente / prorroga) and `Pago` (payment: FK to Alumno, `cantidad_boletos` = adult tickets, `cantidad_ninos` = child tickets, `fecha_subida`, `comprobante` image stored on **Cloudinary** via `CloudinaryField`). Payments are stored in tickets, not money (the `monto` field was removed in migration 0004); money is derived from `PRECIO_ADULTO` ($1,250) and `PRECIO_NINO` ($950) in `models.py` (`Pago.monto`, `pesos()`). Both ticket types count toward the student's min/max range. `Pago.clean` requires at least 1 ticket in total.
- `tickets/admin.py`: all app behavior lives here.
  - `AlumnoAdmin` uses `anotar_boletos()` (adultos, ninos, total_boletos, monto_pagado) in `get_queryset` so the `boletos_pagados` and `monto_pagado` columns are sortable; the quick-payment student list reuses it. It also makes `estado` inline-editable in the list view (`list_editable` is set per-request in `changelist_view`).
  - Non-superusers get `nombre`, `invitados_min` and `invitados_max` as read-only (`get_readonly_fields`), so staff can only change `estado` and add `Pago` rows.
  - `UserAdmin` replaces the stock one: the add form asks only for `username`, `first_name`, `last_name` and `groups`. `save_model` sets `is_staff`, the password from `settings.DEFAULT_PASSWORD` (env `DEFAULT_PASSWORD`, default `nueva`) and a `Perfil` with `debe_cambiar_password=True`.
  - `get_image_html` renders a click-to-zoom receipt thumbnail. It is shared by `PagoInline`, `PagoAdmin` and `AlumnoAdmin.ultimo_comprobante`.
  - Quick payment modal: `PagoAdmin.get_urls()` adds a JSON student list and a POST endpoint; `templates/admin/tickets/pago/_pago_rapido.html` (Alpine.js) intercepts links to the Pago add form on the dashboard and the Pago changelist.
- Forced password change: `tickets/middleware.py` redirects any user whose `Perfil.debe_cambiar_password` is True to `admin:password_change` (only that page, logout and static are allowed). `tickets/views.py:CambioPasswordView`, routed in `core/urls.py` ahead of `admin.site.urls`, clears the flag and rejects the default password. Users without a `Perfil` (e.g. `createsuperuser`) are never forced.
- `core/settings.py`: config comes from `.env` through `python-dotenv`. Required vars are `CLOUDINARY_CLOUD_NAME`, `CLOUDINARY_API_KEY`, `CLOUDINARY_API_SECRET`, `SECRET_KEY` and `DEBUG` (the string `"True"` enables it). `ALLOWED_HOSTS`, `CSRF_TRUSTED_ORIGINS` and `DEFAULT_PASSWORD` are also read from the environment.

## Gotchas

- `.gitignore` lists `*.sqlite3`, yet `db.sqlite3` is tracked and used as a backup/transport of production data. Treat the file as real data. In Docker it is only the seed: `entrypoint.sh` copies it to `DB_PATH` (`/app/data`, the volume) when the volume is empty and never overwrites an existing database.
- Static files are collected during `docker build` with `CompressedManifestStaticFilesStorage`; any file referenced with `static()` must exist in `static/` (tracked in git) or every admin page fails with `DEBUG=False`. The committed `staticfiles/` directory is not used by the image (it is in `.dockerignore`).
- Unfold ships a precompiled Tailwind build: utility classes it doesn't use itself don't exist. Define missing ones in `static/css/promadmin.css`.
- Payments are counted in tickets; the organizers' reports are in money ($1,250 adult, $950 child). Pagos created before migration 0006 are all adult tickets.
- `settings.py` header comments mention Django 6.0, but the pinned version is 5.2.7.
