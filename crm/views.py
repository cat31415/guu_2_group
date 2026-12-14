import calendar as cal
import mimetypes
from datetime import datetime, timedelta
from decimal import Decimal, InvalidOperation
from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required, permission_required
from django.core.exceptions import ValidationError
from django.core.paginator import Paginator
from django.db import IntegrityError, transaction
from django.db.models import Q, Sum, Count
from django.http import FileResponse, Http404, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST
from .forms import PropertyForm, ClientForm, InteractionForm, AppointmentForm, DealForm, SettingsForm
from .models import AgencySettings, Property, PropertyPhoto, Client, Appointment, Deal
from .services import save_appointment, save_deal, save_property, save_client

def access(perm):
    def decorator(view):
        return login_required(permission_required('crm.' + perm, raise_exception=True)(view))
    return decorator

def new_record_defaults(request):
    initial = {'agent': request.user.pk}
    for field in ('property', 'client'):
        value = request.GET.get(field, '')
        if value.isdecimal():
            initial[field] = value
    return initial

def add_validation(form, error):
    # Cross-record failures belong at form level and cannot crash on an excluded model field.
    for message in error.messages:
        form.add_error(None, message)

def page_for(request, items):
    return Paginator(items, 12).get_page(request.GET.get('page'))

def card_events(request, record):
    events = record.appointments.select_related('property', 'client', 'agent')
    upcoming = Q(status=Appointment.Status.PLANNED, ends_at__gt=timezone.now())
    history = events.exclude(upcoming).order_by('-starts_at', '-pk')
    return {
        'events': events.filter(upcoming),
        'history': Paginator(history, 10).get_page(request.GET.get('page')),
    }


def money_filter(qs, request, field='price'):
    errors = []
    for param, op in [('min_price','gte'),('max_price','lte')]:
        raw = request.GET.get(param, '').strip()
        if raw:
            try:
                value = Decimal(raw.replace(',', '.'))
                if not value.is_finite() or value < 0 or value > Decimal('999999999999.99'):
                    raise InvalidOperation
                qs = qs.filter(**{field + '__' + op: value})
            except InvalidOperation:
                errors.append('Фильтр цены должен содержать положительное число в пределах 999 999 999 999,99 ₽.')
                qs = qs.none()
    return qs, errors

def filtered_properties(request):
    qs = Property.objects.select_related('agent').prefetch_related('photos')
    if query := request.GET.get('q','').strip():
        qs = qs.filter(Q(title__icontains=query) | Q(address__icontains=query) | Q(district__icontains=query))
    for field in ['kind', 'status', 'agent']:
        value = request.GET.get(field, '')
        if value:
            if field == 'agent' and not value.isdigit():
                qs = qs.none()
            else:
                qs = qs.filter(**{field:value})
    if rooms := request.GET.get('rooms',''):
        qs = qs.filter(rooms=rooms) if rooms.isdigit() and len(rooms)<4 else qs.none()
    return money_filter(qs, request)

@access('view_property')
def dashboard(request):
    today = timezone.localdate()
    events = Appointment.objects.select_related('property','client','agent').filter(starts_at__date=today, status=Appointment.Status.PLANNED)
    total = Deal.objects.filter(status=Deal.Status.COMPLETED).aggregate(v=Sum('commission_amount'))['v'] or 0
    return render(request, 'crm/dashboard.html', {
        'page_title':'Обзор агентства', 'today':today,
        'property_count':Property.objects.filter(status=Property.Status.ACTIVE).count(),
        'client_count':Client.objects.exclude(status=Client.Status.CLOSED).count(),
        'event_count':events.count(), 'commission_total':total,
        'events':events[:5], 'properties':Property.objects.prefetch_related('photos').filter(status=Property.Status.ACTIVE)[:3],
        'deals':Deal.objects.select_related('property','client','agent')[:4],
        'upcoming':Appointment.objects.select_related('property','client','agent').filter(starts_at__date__gt=today,status=Appointment.Status.PLANNED)[:3],
    })

@access('view_property')
def property_list(request):
    qs, errors = filtered_properties(request)
    return render(request, 'crm/properties.html', {'page_title':'Объекты недвижимости','page':page_for(request,qs),'total':qs.count(),'kinds':Property.Kind.choices,'statuses':Property.Status.choices,'filter_errors':errors})

@access('view_property')
def property_detail(request, pk):
    prop = get_object_or_404(Property.objects.select_related('agent').prefetch_related('photos'),pk=pk)
    return render(request, 'crm/property_detail.html', {
        'page_title': prop.title, 'object': prop,
        'deals': prop.deals.select_related('client', 'agent'),
        **card_events(request, prop),
    })

@login_required
def property_form(request, pk=None):
    if not request.user.has_perm('crm.change_property' if pk else 'crm.add_property'):
        from django.core.exceptions import PermissionDenied
        raise PermissionDenied
    instance = get_object_or_404(Property,pk=pk) if pk else None
    form = PropertyForm(request.POST or None,request.FILES or None,instance=instance,initial=None if instance else {'agent': request.user.pk})
    if request.method=='POST' and form.is_valid():
        try:
            with transaction.atomic():
                prop = save_property(form.save(commit=False))
                for file in form.cleaned_data['photos']:
                    PropertyPhoto.objects.create(property=prop,image=file)
            messages.success(request,'Объект сохранён.')
            return redirect(prop)
        except ValidationError as error:
            add_validation(form,error)
    return render(request,'crm/form.html',{'page_title':'Редактирование объекта' if pk else 'Новый объект','form':form,'back':instance.get_absolute_url() if instance else reverse('property_list'),'multipart':True,'form_kind':'property'})

@access('view_property')
def photo(request,pk):
    item=get_object_or_404(PropertyPhoto,pk=pk)
    if not item.image or not item.image.storage.exists(item.image.name):
        raise Http404
    response=FileResponse(item.image.open('rb'),content_type=mimetypes.guess_type(item.image.name)[0] or 'application/octet-stream')
    response['Cache-Control']='private, max-age=3600'
    return response

@require_POST
@access('change_property')
def photo_delete(request,pk):
    item=get_object_or_404(PropertyPhoto,pk=pk)
    prop=item.property
    name, storage=item.image.name,item.image.storage
    with transaction.atomic():
        item.delete()
        transaction.on_commit(lambda:storage.delete(name))
    messages.success(request,'Фотография удалена.')
    return redirect(prop)

@access('view_client')
def client_list(request):
    qs=Client.objects.select_related('agent').annotate(interaction_count=Count('interactions')).order_by('name','pk')
    if q:=request.GET.get('q','').strip():
        qs=qs.filter(Q(name__icontains=q)|Q(phone__icontains=q)|Q(email__icontains=q)|Q(request__icontains=q))
    if status:=request.GET.get('status',''):
        qs=qs.filter(status=status)
    return render(request,'crm/clients.html',{'page_title':'Клиенты','page':page_for(request,qs),'total':qs.count(),'statuses':Client.Status.choices})

@access('view_client')
def client_detail(request,pk):
    client=get_object_or_404(Client.objects.select_related('agent'),pk=pk)
    return render(request, 'crm/client_detail.html', {
        'page_title': client.name, 'object': client,
        'interactions': client.interactions.select_related('author'),
        'deals': client.deals.select_related('property', 'agent'),
        **card_events(request, client),
    })

@login_required
def client_form(request,pk=None):
    if not request.user.has_perm('crm.change_client' if pk else 'crm.add_client'):
        from django.core.exceptions import PermissionDenied
        raise PermissionDenied
    instance=get_object_or_404(Client,pk=pk) if pk else None
    form=ClientForm(request.POST or None,instance=instance,initial=None if instance else {'agent': request.user.pk})
    if request.method=='POST' and form.is_valid():
        try:
            client = save_client(form.save(commit=False))
            messages.success(request,'Клиент сохранён.')
            return redirect(client)
        except ValidationError as error:
            add_validation(form, error)
    return render(request,'crm/form.html',{'page_title':'Редактирование клиента' if pk else 'Новый клиент','form':form,'back':instance.get_absolute_url() if instance else reverse('client_list')})

@access('add_interaction')
def interaction_form(request,pk):
    client=get_object_or_404(Client,pk=pk)
    form=InteractionForm(request.POST or None,initial={'occurred_at':timezone.now()})
    if request.method=='POST' and form.is_valid():
        item=form.save(commit=False)
        item.client=client
        item.author=request.user
        item.full_clean()
        item.save()
        messages.success(request,'Взаимодействие добавлено в историю клиента.')
        return redirect(client)
    return render(request,'crm/form.html',{'page_title':'Взаимодействие с клиентом','subtitle':client.name,'form':form,'back':client.get_absolute_url()})

@access('view_appointment')
def calendar(request):
    today=timezone.localdate()
    try:
        month=datetime.strptime(request.GET.get('month',today.strftime('%Y-%m')),'%Y-%m').date().replace(day=1)
        if not Appointment.MIN_YEAR <= month.year <= Appointment.MAX_YEAR:
            raise ValueError
    except ValueError:
        month=today.replace(day=1)
    prev=(month-timedelta(days=1)).replace(day=1)
    next_month=(month.replace(day=28)+timedelta(days=4)).replace(day=1)
    if prev.year < Appointment.MIN_YEAR:
        prev = None
    if next_month.year > Appointment.MAX_YEAR:
        next_month = None
    grid=cal.Calendar(0).monthdatescalendar(month.year,month.month)
    qs=Appointment.objects.select_related('property','client','agent').filter(starts_at__date__gte=grid[0][0],starts_at__date__lte=grid[-1][-1])
    if status:=request.GET.get('status',''):
        qs=qs.filter(status=status)
    if kind:=request.GET.get('kind',''):
        qs=qs.filter(kind=kind)
    events=list(qs)
    days=[]
    for week in grid:
        days.append([{'date':d,'current':d.month==month.month,'today':d==today,'events':[e for e in events if timezone.localdate(e.starts_at)==d]} for d in week])
    return render(request, 'crm/calendar.html', {
        'page_title': 'Календарь', 'month': month, 'prev': prev, 'next': next_month,
        'min_year': Appointment.MIN_YEAR, 'max_year': Appointment.MAX_YEAR,
        'weeks': days, 'events': events,
        'statuses': Appointment.Status.choices, 'kinds': Appointment.Kind.choices,
    })

@access('view_appointment')
def appointment_detail(request,pk):
    event=get_object_or_404(Appointment.objects.select_related('property','client','agent'),pk=pk)
    return render(request,'crm/appointment_detail.html',{'page_title':event.get_kind_display(),'object':event})

@login_required
def appointment_form(request,pk=None):
    if not request.user.has_perm('crm.change_appointment' if pk else 'crm.add_appointment'):
        from django.core.exceptions import PermissionDenied
        raise PermissionDenied
    instance=get_object_or_404(Appointment,pk=pk) if pk else None
    initial = {} if instance else new_record_defaults(request)
    if not instance:
        start = timezone.now().replace(second=0, microsecond=0) + timedelta(hours=1)
        initial.update(starts_at=start, ends_at=start + timedelta(hours=1))
    form=AppointmentForm(request.POST or None,instance=instance,initial=initial)
    if request.method=='POST' and form.is_valid():
        try:
            event=save_appointment(form.save(commit=False))
            messages.success(request,'Событие сохранено в календаре.')
            return redirect(event)
        except ValidationError as error:
            add_validation(form,error)
    return render(request,'crm/form.html',{'page_title':'Редактирование события' if pk else 'Новое событие','form':form,'back':instance.get_absolute_url() if instance else reverse('calendar'),'subtitle':'Время указано по Москве. Пересечения сотрудника, клиента и объекта проверяются при сохранении.'})

@access('view_property')
def map_view(request):
    qs,errors=filtered_properties(request)
    located=qs.filter(latitude__isnull=False,longitude__isnull=False)
    return render(request,'crm/map.html',{'page_title':'Карта объектов','properties':located,'total':qs.count(),'missing':qs.filter(latitude__isnull=True).count(),'statuses':Property.Status.choices,'filter_errors':errors,'map_config':{'tileUrl':settings.MAP_TILE_URL,'attribution':settings.MAP_ATTRIBUTION},'markers':[{'id':p.pk,'lat':float(p.latitude),'lng':float(p.longitude),'title':p.title,'address':p.address,'price':str(p.price),'url':p.get_absolute_url(),'status':p.get_status_display()} for p in located]})

@access('view_deal')
def deal_list(request):
    qs=Deal.objects.select_related('property','client','agent')
    if q:=request.GET.get('q','').strip(): qs=qs.filter(Q(property__title__icontains=q)|Q(client__name__icontains=q))
    if status:=request.GET.get('status',''): qs=qs.filter(status=status)
    return render(request,'crm/deals.html',{'page_title':'Сделки','page':page_for(request,qs),'total':qs.count(),'statuses':Deal.Status.choices,'completed_commission':qs.filter(status=Deal.Status.COMPLETED).aggregate(v=Sum('commission_amount'))['v'] or 0})

def other_open_deals(deal):
    others = Deal.objects.filter(status__in=(Deal.Status.DRAFT, Deal.Status.SIGNED))
    if deal:
        others = others.filter(property_id=deal.property_id).exclude(pk=deal.pk)
    return others.select_related('client').only('property_id', 'client__name', 'status').order_by('property_id', 'pk')


@access('view_deal')
def deal_detail(request,pk):
    deal=get_object_or_404(Deal.objects.select_related('property','client','agent'),pk=pk)
    return render(request, 'crm/deal_detail.html', {
        'page_title': f'Сделка № {deal.pk:04}', 'object': deal,
        'open_deals': other_open_deals(deal),
    })

@login_required
def deal_form(request,pk=None):
    if not request.user.has_perm('crm.change_deal' if pk else 'crm.add_deal'):
        from django.core.exceptions import PermissionDenied
        raise PermissionDenied
    instance=get_object_or_404(Deal,pk=pk) if pk else None
    if instance and instance.status == Deal.Status.COMPLETED and request.method != 'POST':
        messages.info(request,'Завершённая сделка доступна только для просмотра.')
        return redirect(instance)
    initial = {} if instance else new_record_defaults(request)
    form=DealForm(request.POST or None,instance=instance,initial=initial)
    if request.method=='POST' and form.is_valid():
        try:
            deal=save_deal(form.save(commit=False))
            messages.success(request,'Сделка сохранена. Комиссия рассчитана автоматически.')
            return redirect(deal)
        except ValidationError as error:
            add_validation(form,error)
        except IntegrityError as error:
            if getattr(getattr(error.__cause__, 'diag', None), 'constraint_name', None) != 'one_completed_deal_per_property':
                raise
            form.add_error(None,'Объект уже продан. Обновите страницу и проверьте связанные сделки.')
    open_deals = other_open_deals(instance) if request.user.has_perm('crm.view_deal') else []
    return render(request, 'crm/form.html', {
        'page_title': 'Редактирование сделки' if pk else 'Новая сделка',
        'form': form, 'form_kind': 'deal', 'open_deals': open_deals,
        'back': instance.get_absolute_url() if instance else reverse('deal_list'),
        'subtitle': 'При завершении сделки объект получает статус «Продан», его запланированные '
                    'события отменяются. Завершённая сделка доступна только для просмотра.',
    })

@access('change_agencysettings')
def agency_settings(request):
    form=SettingsForm(request.POST or None,instance=AgencySettings.current())
    if request.method=='POST' and form.is_valid():
        form.save()
        messages.success(request,'Настройки обновлены. Ставки существующих сделок сохранены.')
        return redirect('agency_settings')
    return render(request,'crm/form.html',{'page_title':'Настройки агентства','form':form,'back':reverse('dashboard'),'subtitle':'Ставка применяется к новым сделкам. Уже сохранённые сделки используют свою ставку.'})

def health(request):
    from django.db import connection
    with connection.cursor() as cursor:
        cursor.execute('SELECT 1')
        cursor.fetchone()
    return JsonResponse({'status':'ok'})
