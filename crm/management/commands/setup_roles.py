from django.contrib.auth.models import Group, Permission
from django.core.management.base import BaseCommand

class Command(BaseCommand):
    help='Создать роль сотрудника агентства (общая база, без удаления записей и настроек).'

    def handle(self,*args,**options):
        group,_=Group.objects.get_or_create(name='Сотрудники агентства')
        perms=Permission.objects.filter(content_type__app_label='crm').exclude(content_type__model='agencysettings').exclude(codename__startswith='delete_')
        group.permissions.set(perms)
        self.stdout.write(self.style.SUCCESS('Роль «Сотрудники агентства» настроена.'))
