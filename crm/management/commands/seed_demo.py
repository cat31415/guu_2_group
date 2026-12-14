import os
from datetime import datetime, time, timedelta
from decimal import Decimal
from pathlib import Path
from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.files import File
from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone
from crm.models import AgencySettings, Property, PropertyPhoto, Client, Interaction, Appointment, Deal
from crm.services import save_deal, save_appointment

class Command(BaseCommand):
    help='Создать учебные данные один раз. Повторный запуск не меняет существующие данные и пароли.'

    @transaction.atomic
    def handle(self,*args,**options):
        call_command('setup_roles',stdout=self.stdout)
        if Property.objects.exists() or Client.objects.exists() or Deal.objects.exists():
            self.stdout.write('База уже содержит данные. Учебные записи не добавлены; пароли не изменены.')
            return
        User=get_user_model()
        passwords={
            'admin':os.getenv('DEMO_ADMIN_PASSWORD','Kvartal-Admin-2026!'),
            'agent':os.getenv('DEMO_AGENT_PASSWORD','Kvartal-Agent-2026!'),
            'agent2':os.getenv('DEMO_AGENT2_PASSWORD','Kvartal-Agent2-2026!'),
        }
        users=[]
        for username,first,last in [('admin','Анна','Миронова'),('agent','Илья','Соколов'),('agent2','Мария','Белова')]:
            user,created=User.objects.get_or_create(username=username,defaults={'first_name':first,'last_name':last,'is_superuser':username=='admin','is_staff':username=='admin','email':f'{username}@example.test'})
            if created:
                user.set_password(passwords[username]);user.save()
            if username!='admin':user.groups.add(Group.objects.get(name='Сотрудники агентства'))
            users.append(user)
        admin,agent,agent2=users
        AgencySettings.current()
        records=[
            ('Светлая квартира в Хамовниках','Москва, ул. Усачёва, 11','Хамовники','apartment','68.5',2,5,'24900000','55.728400','37.569600','active','living.jpg',agent),
            ('Студия у парка','Москва, ул. Сокольнический Вал, 24','Сокольники','apartment','29.4',0,7,'11200000','55.793600','37.674300','active','studio.jpg',agent2),
            ('Квартира с видом на реку','Москва, ул. Автозаводская, 23','Даниловский','apartment','84.2',3,16,'31800000','55.704900','37.637100','active','kitchen.jpg',agent),
            ('Семейная квартира на Соколе','Москва, ул. Алабяна, 10','Сокол','apartment','75.6',3,4,'22400000','55.800000','37.507300','reserved','living.jpg',agent2),
            ('Компактная квартира у метро','Москва, ул. Профсоюзная, 58','Черёмушки','apartment','42.1',1,8,'13800000','55.670300','37.552900','active','studio.jpg',agent),
            ('Дом с садом','Москва, пос. Внуково, ул. Центральная, 5','Внуково','house','148',5,2,'28500000','55.611900','37.296300','active','house.jpg',agent2),
            ('Офис на Новослободской','Москва, ул. Новослободская, 20','Тверской','commercial','112',0,2,'36500000','55.781500','37.599100','active','kitchen.jpg',agent),
            ('Учебная завершённая продажа','Москва, ул. Малая Филёвская, 14','Фили-Давыдково','apartment','52',2,6,'16000000','55.736800','37.462500','active','living.jpg',agent),
        ]
        properties=[]
        for title,address,district,kind,area,rooms,floor,price,lat,lon,status,filename,owner in records:
            prop=Property(title=title,address=address,district=district,kind=kind,area=area,rooms=rooms,floor=floor,price=price,latitude=lat,longitude=lon,status=status,agent=owner,description='Учебный объект. Просторная планировка, удобная транспортная доступность и развитая инфраструктура района. Адрес и координаты приведены для демонстрации CRM; фотографии иллюстративные и не изображают объект по этому адресу.')
            prop.full_clean();prop.save();properties.append(prop)
            image=Path(settings.BASE_DIR)/'demo'/'photos'/filename
            if not image.exists():raise CommandError(f'Нет демонстрационной фотографии: {image}')
            with image.open('rb') as stream:
                PropertyPhoto.objects.create(property=prop,image=File(stream,name=f'demo-{prop.pk}-{filename}'),caption='Иллюстративная учебная фотография')
        clients=[]
        for name,phone,email,budget,request,owner,status in [
            ('Алексей Воронов','+7 (000) 000-00-01','alexey@example.test','26000000','Двухкомнатная квартира в Хамовниках. Важны светлая кухня и близость к парку.',agent,'active'),
            ('Елена Крылова','+7 (000) 000-00-02','elena@example.test','12000000','Студия рядом с метро и парком. Рассматривает Сокольники.',agent2,'new'),
            ('Дмитрий Лебедев','+7 (000) 000-00-03','dmitry@example.test','33000000','Трёхкомнатная квартира с видом на воду, высокий этаж.',agent,'active'),
            ('Ольга Зайцева','+7 (000) 000-00-04','olga@example.test','23000000','Квартира для семьи. Три комнаты и школа в пешей доступности.',agent2,'active'),
            ('Сергей Орлов','+7 (000) 000-00-05','sergey@example.test','17000000','Покупка двухкомнатной квартиры. Учебная сделка завершена.',agent,'closed'),
            ('Наталья Романова','+7 (000) 000-00-06','natalia@example.test','30000000','Дом с участком в пределах Москвы.',agent2,'new'),
        ]:
            client=Client(name=name,phone=phone,email=email,budget=budget,request=request,agent=owner,status=status)
            client.full_clean();client.save();clients.append(client)
        now=timezone.now()
        for i,client in enumerate(clients[:4]):
            Interaction.objects.create(client=client,kind='call',occurred_at=now-timedelta(days=2,hours=i),text='Уточнили бюджет и пожелания. Клиент согласен на подборку подходящих объектов.',author=client.agent)
        Interaction.objects.create(client=clients[0],kind='note',occurred_at=now-timedelta(days=1),text='Отправлена подборка из трёх вариантов. Клиент выбрал квартиру в Хамовниках для первого показа.',author=agent)
        today=timezone.localdate()
        for prop,client,owner,day,hour,kind in [
            (properties[0],clients[0],agent,0,11,'showing'),
            (properties[1],clients[1],agent2,0,14,'showing'),
            (properties[3],clients[3],agent2,0,16,'signing'),
            (properties[2],clients[2],agent,1,12,'showing'),
            (properties[5],clients[5],agent2,2,13,'showing'),
        ]:
            start=timezone.make_aware(datetime.combine(today+timedelta(days=day),time(hour)))
            save_appointment(Appointment(property=prop,client=client,agent=owner,kind=kind,starts_at=start,ends_at=start+timedelta(hours=1),notes='Учебное событие. Встреча у входа в здание.'))
        save_deal(Deal(property=properties[7],client=clients[4],agent=agent,amount=Decimal('16000000'),date=today-timedelta(days=3),status='completed',rate=Decimal('2.50'),notes='Учебная завершённая сделка. Комиссия 400 000,00 ₽.'))
        save_deal(Deal(property=properties[3],client=clients[3],agent=agent2,amount=Decimal('22000000'),date=today+timedelta(days=2),status='signed',rate=Decimal('2.50'),notes='Учебная сделка. Документы на подписании.'))
        save_deal(Deal(property=properties[0],client=clients[0],agent=agent,amount=Decimal('24500000'),date=today+timedelta(days=5),status='draft',rate=Decimal('2.00'),notes='Учебные переговоры, индивидуальная ставка 2 %.'))
        self.stdout.write(self.style.SUCCESS('Созданы 8 объектов с фото, 6 клиентов, 5 взаимодействий, 5 событий, 3 сделки. Учётные записи: admin, agent, agent2. Пароли см. README или переменные DEMO_*_PASSWORD.'))
