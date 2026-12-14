"""Acceptance and regression checks, executed against PostgreSQL, not SQLite."""
import io
import tempfile
from datetime import timedelta
from decimal import Decimal
from PIL import Image
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.db import IntegrityError, connection, transaction
from django.db.models.deletion import ProtectedError
from django.test import Client as HttpClient, TestCase, TransactionTestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from .forms import PropertyForm
from .models import AgencySettings, Property, PropertyPhoto, Client, Interaction, Appointment, Deal, commission
from .services import save_appointment, save_deal, save_property

def picture(name='room.jpg'):
    buffer=io.BytesIO()
    Image.new('RGB',(50,50),'#aad0ac').save(buffer,format='JPEG')
    return SimpleUploadedFile(name,buffer.getvalue(),content_type='image/jpeg')

class CRMScenarios(TestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.media=tempfile.TemporaryDirectory()
        cls.override=override_settings(MEDIA_ROOT=cls.media.name)
        cls.override.enable()
        cls.addClassCleanup(cls.media.cleanup)
        cls.addClassCleanup(cls.override.disable)

    @classmethod
    def setUpTestData(cls):
        call_command('setup_roles',verbosity=0,stdout=io.StringIO())
        User=get_user_model()
        cls.agent=User.objects.create_user('agent',password='Test-password-2026',first_name='Иван')
        cls.agent.groups.add(Group.objects.get(name='Сотрудники агентства'))
        cls.other=User.objects.create_user('other',password='Test-password-2026')
        cls.other.groups.add(Group.objects.get(name='Сотрудники агентства'))
        cls.admin=User.objects.create_superuser('admin',password='Test-password-2026')
        cls.prop=Property.objects.create(title='Квартира у парка',address='Учебная, 1',area='62.5',rooms=2,price='10000000',latitude='55.75',longitude='37.61',agent=cls.agent)
        cls.prop2=Property.objects.create(title='Вторая квартира',address='Учебная, 2',area='42',rooms=1,price='8000000',agent=cls.other)
        cls.person=Client.objects.create(name='Учебный клиент',phone='+7 (000) 123-45-67',request='Две комнаты',agent=cls.agent)
        cls.person2=Client.objects.create(name='Второй клиент',phone='+7 (000) 123-45-68',agent=cls.other)

    def setUp(self):
        self.client.force_login(self.agent)

    def property_payload(self,**kwargs):
        return dict(title='Новый объект',address='Москва, Учебная, 7',kind='apartment',area='40.50',rooms='1',floor='3',price='9800000.00',status='active',agent=self.agent.pk,latitude='55.750000',longitude='37.610000',**kwargs)

    def event(self,**kwargs):
        start=timezone.now().replace(second=0,microsecond=0)+timedelta(days=1)
        values=dict(property=self.prop,client=self.person,agent=self.agent,starts_at=start,ends_at=start+timedelta(hours=1))
        values.update(kwargs)
        return Appointment(**values)

    def deal(self,**kwargs):
        values=dict(property=self.prop,client=self.person,agent=self.agent,amount=Decimal('10000000.00'),rate=Decimal('2.50'))
        values.update(kwargs)
        return Deal(**values)

    def test_01_database_is_postgresql(self):
        self.assertEqual(connection.vendor,'postgresql')

    def test_02_anonymous_cannot_read_records_or_photos(self):
        self.client.logout()
        photo=PropertyPhoto.objects.create(property=self.prop,image=picture())
        for url in ['/',reverse('property_list'),reverse('client_list'),reverse('calendar'),reverse('map'),reverse('deal_list'),photo.get_absolute_url()]:
            with self.subTest(url=url):self.assertRedirects(self.client.get(url),f'/login/?next={url}',fetch_redirect_response=False)

    def test_03_login_and_logout(self):
        self.client.logout()
        self.assertFalse(self.client.login(username='agent',password='wrong'))
        response=self.client.post('/login/',{'username':'agent','password':'Test-password-2026'})
        self.assertRedirects(response,'/')
        self.assertEqual(self.client.get('/logout/').status_code,405)
        self.assertRedirects(self.client.post('/logout/'),'/login/')

    def test_04_employee_cannot_change_settings_or_enter_admin(self):
        self.assertEqual(self.client.get('/settings/').status_code,403)
        self.assertEqual(self.client.post('/settings/',{'name':'Другой','commission_rate':'99'}).status_code,403)
        self.assertEqual(self.client.get('/admin/').status_code,302)

    def test_05_user_without_role_is_denied(self):
        user=get_user_model().objects.create_user('unassigned')
        self.client.force_login(user)
        for url in ['/', '/properties/new/', '/clients/new/', '/events/new/', '/deals/new/']:
            with self.subTest(url=url):self.assertEqual(self.client.get(url).status_code,403)

    def test_06_csrf_is_required(self):
        client=HttpClient(enforce_csrf_checks=True);client.force_login(self.agent)
        self.assertEqual(client.post('/clients/new/',{'name':'Без токена'}).status_code,403)

    def test_07_create_property_with_multiple_photos(self):
        data=self.property_payload();data['photos']=[picture(),picture('second.jpg')]
        response=self.client.post('/properties/new/',data)
        prop=Property.objects.get(title='Новый объект')
        self.assertRedirects(response,prop.get_absolute_url())
        self.assertEqual(prop.photos.count(),2)
        photo=prop.photos.first()
        self.assertTrue(photo.image.storage.exists(photo.image.name))
        self.assertEqual(self.client.get(photo.get_absolute_url()).status_code,200)
        self.assertContains(self.client.get(prop.get_absolute_url()),'Новый объект')

    def test_08_invalid_second_photo_prevents_entire_create(self):
        data=self.property_payload();data['photos']=[picture(),SimpleUploadedFile('bad.jpg',b'not an image',content_type='image/jpeg')]
        response=self.client.post('/properties/new/',data)
        self.assertEqual(response.status_code,200)
        self.assertTrue(response.context['form'].errors.get('photos'))
        self.assertFalse(Property.objects.filter(title='Новый объект').exists())

    def test_09_coordinate_pair_and_range(self):
        for lat,lon in [('55',''),('91','37'),('55','181')]:
            data=self.property_payload();data.update(latitude=lat,longitude=lon)
            with self.subTest(lat=lat,lon=lon):self.assertFalse(PropertyForm(data).is_valid())
        data=self.property_payload();data.update(latitude='0',longitude='0')
        self.assertTrue(PropertyForm(data).is_valid())

    def test_10_nonpositive_values_rejected(self):
        for field,value in [('price','0'),('price','-1'),('area','0'),('rooms','-1')]:
            data=self.property_payload();data[field]=value
            with self.subTest(field=field,value=value):self.assertFalse(PropertyForm(data).is_valid())

    def test_11_property_edit_persists(self):
        data=self.property_payload();data['title']='Обновлённый объект'
        response=self.client.post(reverse('property_edit',args=[self.prop.pk]),data)
        self.assertEqual(response.status_code,302)
        self.prop.refresh_from_db();self.assertEqual(self.prop.title,'Обновлённый объект')

    def test_12_property_search_and_filters(self):
        response=self.client.get('/properties/',{'q':'у парка','kind':'apartment','rooms':'2','max_price':'11000000'})
        self.assertContains(response,'Квартира у парка');self.assertNotContains(response,'Вторая квартира')

    def test_13_malformed_price_filter_never_crashes(self):
        for value in ['NaN','Infinity','-1','not-a-price','1e9999']:
            with self.subTest(value=value):
                response=self.client.get('/properties/',{'max_price':value})
                self.assertEqual(response.status_code,200)
                self.assertContains(response,'Фильтр цены')

    def test_14_create_client_and_validate_contacts(self):
        payload=dict(name='Новый клиент',phone='+7 (000) 000-00-00',email='client@example.test',agent=self.agent.pk,status='new',budget='15000000',request='Хочу дом')
        self.assertEqual(self.client.post('/clients/new/',payload).status_code,302)
        payload.update(phone='abc',email='invalid')
        response=self.client.post('/clients/new/',payload)
        self.assertEqual(response.status_code,200)
        self.assertIn('phone',response.context['form'].errors)
        self.assertIn('email',response.context['form'].errors)

    def test_15_interaction_is_linked_and_author_is_authenticated_user(self):
        response=self.client.post(reverse('interaction_create',args=[self.person.pk]),{'kind':'call','occurred_at':'2026-12-11T10:30','text':'Обсудили бюджет','author':self.other.pk})
        self.assertRedirects(response,self.person.get_absolute_url())
        item=Interaction.objects.get();self.assertEqual(item.author,self.agent);self.assertEqual(item.client,self.person)
        self.assertContains(self.client.get(self.person.get_absolute_url()),'Обсудили бюджет')

    def test_16_appointment_roundtrip_uses_moscow_time(self):
        response=self.client.post('/events/new/',dict(property=self.prop.pk,client=self.person.pk,agent=self.agent.pk,kind='showing',starts_at='2026-12-15T10:00',ends_at='2026-12-15T11:00',status='planned',notes='Учебный показ'))
        item=Appointment.objects.get();self.assertRedirects(response,item.get_absolute_url())
        self.assertEqual(timezone.localtime(item.starts_at).hour,10)
        self.assertContains(self.client.get('/calendar/',{'month':'2026-12'}),'Учебный клиент')

    def test_17_appointment_end_before_start_rejected(self):
        event=self.event();event.ends_at=event.starts_at
        with self.assertRaises(ValidationError):save_appointment(event)
        self.assertEqual(Appointment.objects.count(),0)

    def test_18_overlapping_agent_is_rejected(self):
        first=save_appointment(self.event())
        with self.assertRaises(ValidationError):save_appointment(self.event(property=self.prop2,client=self.person2,starts_at=first.starts_at,ends_at=first.ends_at))

    def test_19_overlapping_property_is_rejected(self):
        first=save_appointment(self.event())
        with self.assertRaises(ValidationError):save_appointment(self.event(agent=self.other,client=self.person2,starts_at=first.starts_at,ends_at=first.ends_at))

    def test_20_overlapping_client_is_rejected(self):
        first=save_appointment(self.event())
        with self.assertRaises(ValidationError):save_appointment(self.event(agent=self.other,property=self.prop2,starts_at=first.starts_at,ends_at=first.ends_at))

    def test_21_adjacent_events_and_self_edit_allowed(self):
        first=save_appointment(self.event())
        save_appointment(self.event(starts_at=first.ends_at,ends_at=first.ends_at+timedelta(hours=1)))
        first.notes='Уточнение';save_appointment(first)
        self.assertEqual(Appointment.objects.count(),2)

    def test_22_cancellation_frees_slot(self):
        first=save_appointment(self.event(status='cancelled'))
        save_appointment(self.event(starts_at=first.starts_at,ends_at=first.ends_at))
        self.assertEqual(Appointment.objects.count(),2)

    def test_23_map_only_includes_located_objects_and_zero_is_valid(self):
        self.prop.latitude=0;self.prop.longitude=0;self.prop.save()
        response=self.client.get('/map/')
        self.assertEqual(len(response.context['markers']),1)
        self.assertEqual(response.context['markers'][0]['lat'],0)
        self.assertEqual(response.context['missing'],1)

    def test_24_map_escapes_user_text(self):
        self.prop.title='</script><img src=x onerror=alert(1)>';self.prop.save()
        response=self.client.get('/map/')
        self.assertNotContains(response,'</script><img src=x')
        self.assertContains(response,'\\u003C/script\\u003E')

    def test_25_commission_examples_and_half_up(self):
        for amount,rate,expected in [('10000000','2.5','250000.00'),('1','0.5','0.01'),('125.55','3.5','4.39'),('999.99','100','999.99'),('200','0','0.00'),('10.01','50','5.01')]:
            with self.subTest(amount=amount,rate=rate):self.assertEqual(commission(amount,rate),Decimal(expected))

    def test_26_server_ignores_posted_commission(self):
        data=dict(property=self.prop.pk,client=self.person.pk,agent=self.agent.pk,amount='10000000',date='2026-12-11',status='draft',rate='2.5',commission_amount='1')
        response=self.client.post('/deals/new/',data)
        deal=Deal.objects.get();self.assertRedirects(response,deal.get_absolute_url())
        self.assertEqual(deal.commission_amount,Decimal('250000.00'))

    def test_27_default_rate_changes_only_new_deals(self):
        deal=save_deal(self.deal())
        self.client.force_login(self.admin)
        self.assertRedirects(self.client.post('/settings/',{'name':'Учебное агентство','commission_rate':'3'}),'/settings/')
        deal.refresh_from_db();self.assertEqual(deal.rate,Decimal('2.50'))
        response=self.client.get('/deals/new/');self.assertEqual(response.context['form'].fields['rate'].initial,Decimal('3'))

    def test_28_completed_deal_marks_property_sold_and_cancels_events(self):
        event=save_appointment(self.event())
        deal=save_deal(self.deal(status='completed'))
        self.prop.refresh_from_db();event.refresh_from_db()
        self.assertEqual(self.prop.status,'sold');self.assertEqual(event.status,'cancelled')
        self.assertEqual(deal.commission_amount,Decimal('250000.00'))

    def test_29_second_sale_is_rejected(self):
        save_deal(self.deal(status='completed'))
        with self.assertRaises(ValidationError):save_deal(self.deal(status='completed'))
        self.assertEqual(Deal.objects.count(),1)

    def test_30_completed_deal_is_immutable(self):
        deal=save_deal(self.deal(status='completed'));deal.amount=Decimal('1')
        with self.assertRaises(ValidationError):save_deal(deal)
        deal.refresh_from_db();self.assertEqual(deal.amount,Decimal('10000000'))
        self.assertRedirects(self.client.get(reverse('deal_edit',args=[deal.pk])),deal.get_absolute_url())

    def test_31_sold_property_cannot_be_reactivated(self):
        save_deal(self.deal(status='completed'));self.prop.refresh_from_db();self.prop.status='active'
        with self.assertRaises(ValidationError):save_property(self.prop)

    def test_32_invalid_deal_does_not_change_property(self):
        with self.assertRaises(ValidationError):save_deal(self.deal(status='completed',rate=Decimal('101')))
        self.prop.refresh_from_db();self.assertEqual(self.prop.status,'active');self.assertEqual(Deal.objects.count(),0)

    def test_33_new_events_on_sold_or_archived_property_rejected(self):
        for status in ['sold','archived']:
            self.prop.status=status;self.prop.save()
            with self.subTest(status=status),self.assertRaises(ValidationError):save_appointment(self.event())

    def test_34_dashboard_excludes_unfinished_commission(self):
        save_deal(self.deal())
        self.assertEqual(self.client.get('/').context['commission_total'],0)
        save_deal(self.deal(property=self.prop2,status='completed'))
        self.assertEqual(self.client.get('/').context['commission_total'],Decimal('250000'))

    def test_35_referenced_records_cannot_be_deleted(self):
        save_deal(self.deal())
        with self.assertRaises(ProtectedError):self.person.delete()
        with self.assertRaises(ProtectedError):self.prop.delete()

    def test_36_database_constraints_defend_direct_invalid_write(self):
        with self.assertRaises(IntegrityError),transaction.atomic():
            Property.objects.filter(pk=self.prop.pk).update(price=-1)
        with self.assertRaises(IntegrityError),transaction.atomic():
            Appointment.objects.create(property=self.prop,client=self.person,agent=self.agent,starts_at=timezone.now(),ends_at=timezone.now()-timedelta(hours=1))

    def test_37_photo_delete_is_post_only_and_authorized(self):
        photo=PropertyPhoto.objects.create(property=self.prop,image=picture())
        url=reverse('photo_delete',args=[photo.pk]);self.assertEqual(self.client.get(url).status_code,405)
        self.assertRedirects(self.client.post(url),self.prop.get_absolute_url())
        self.assertFalse(PropertyPhoto.objects.filter(pk=photo.pk).exists())

    def test_38_all_pages_render_and_missing_record_returns_404(self):
        event=save_appointment(self.event());deal=save_deal(self.deal())
        for url in ['/', '/properties/', '/properties/new/', self.prop.get_absolute_url(), reverse('property_edit',args=[self.prop.pk]), '/clients/', '/clients/new/',self.person.get_absolute_url(),reverse('client_edit',args=[self.person.pk]),reverse('interaction_create',args=[self.person.pk]), '/calendar/','/map/','/deals/','/deals/new/',deal.get_absolute_url(),reverse('deal_edit',args=[deal.pk]),event.get_absolute_url(),reverse('appointment_edit',args=[event.pk]),'/account/password/']:
            with self.subTest(url=url):self.assertEqual(self.client.get(url).status_code,200)
        self.assertEqual(self.client.get('/properties/999999/').status_code,404)

    def test_39_seed_is_idempotent_and_never_resets_password(self):
        before=self.agent.password
        call_command('seed_demo',stdout=io.StringIO())
        self.agent.refresh_from_db();self.assertEqual(self.agent.password,before)
        self.assertEqual(Property.objects.count(),2)

    def test_40_calendar_bad_month_is_handled(self):
        for month in ['not-a-month','9999-12','0001-01','2101-01']:
            with self.subTest(month=month):self.assertEqual(self.client.get('/calendar/',{'month':month}).status_code,200)

class ConcurrentWrites(TransactionTestCase):
    """Two independent PostgreSQL connections race for the same resource."""
    def setUp(self):
        self.agent=get_user_model().objects.create_user('concurrent')
        self.prop=Property.objects.create(title='Конкурентный объект',address='Учебная, 8',area=50,price=10000000,agent=self.agent)
        self.person=Client.objects.create(name='Учебный покупатель',phone='+7 (000) 000-00-00',agent=self.agent)

    def race(self,operation):
        from concurrent.futures import ThreadPoolExecutor
        from threading import Barrier
        from django.db import connections
        barrier=Barrier(2,timeout=10)
        def worker():
            try:
                barrier.wait()
                operation()
                return 'saved'
            except ValidationError:
                return 'rejected'
            finally:
                connections.close_all()
        with ThreadPoolExecutor(max_workers=2) as pool:
            results=list(pool.map(lambda _:worker(),range(2)))
        self.assertCountEqual(results,['saved','rejected'])

    def test_41_concurrent_sales_allow_exactly_one_completion(self):
        def operation():
            save_deal(Deal(property_id=self.prop.pk,client_id=self.person.pk,agent_id=self.agent.pk,amount=10000000,rate=Decimal('2.50'),status='completed'))
        self.race(operation)
        self.assertEqual(Deal.objects.filter(status='completed').count(),1)
        self.prop.refresh_from_db();self.assertEqual(self.prop.status,'sold')

    def test_42_concurrent_appointments_allow_exactly_one_booking(self):
        start=timezone.now()+timedelta(days=2)
        def operation():
            save_appointment(Appointment(property_id=self.prop.pk,client_id=self.person.pk,agent_id=self.agent.pk,starts_at=start,ends_at=start+timedelta(hours=1)))
        self.race(operation)
        self.assertEqual(Appointment.objects.count(),1)
