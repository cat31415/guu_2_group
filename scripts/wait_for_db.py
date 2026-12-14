"""Wait for PostgreSQL after a simultaneous application/database restart."""
import os
import sys
import time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent.parent))
os.environ.setdefault('DJANGO_SETTINGS_MODULE','config.settings')
import django
django.setup()
from django.db import connection, OperationalError

for attempt in range(30):
    try:
        with connection.cursor() as cursor:
            cursor.execute('SELECT 1')
        connection.close()
        break
    except OperationalError:
        connection.close()
        if attempt==29:
            raise SystemExit('PostgreSQL did not become ready within 30 seconds. Check DB configuration.')
        time.sleep(1)
