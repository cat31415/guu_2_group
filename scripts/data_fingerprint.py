"""Read-only fingerprint of subject records and uploaded files."""
import hashlib
import json
import os
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent.parent))
os.environ.setdefault('DJANGO_SETTINGS_MODULE','config.settings')
import django
django.setup()
from django.apps import apps
from django.conf import settings
from django.core.serializers.json import DjangoJSONEncoder
records={model.__name__:list(model.objects.order_by('pk').values()) for model in apps.get_app_config('crm').get_models()}
serialized=json.dumps(records,cls=DjangoJSONEncoder,sort_keys=True,ensure_ascii=False).encode()
files={str(p.relative_to(settings.MEDIA_ROOT)):hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(Path(settings.MEDIA_ROOT).rglob('*')) if p.is_file()}
print(json.dumps({'records_sha256':hashlib.sha256(serialized).hexdigest(),'counts':{k:len(v) for k,v in records.items()},'file_count':len(files),'files_sha256':hashlib.sha256(json.dumps(files,sort_keys=True).encode()).hexdigest()},indent=2))
