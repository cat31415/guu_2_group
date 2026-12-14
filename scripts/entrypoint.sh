#!/bin/sh
set -eu
python scripts/wait_for_db.py
python manage.py migrate --noinput
python manage.py setup_roles
exec python manage.py runserver 0.0.0.0:8000 --noreload
