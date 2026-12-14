"""Mutations of related records go through these transactional services."""
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Q
from .models import Appointment, Deal, Property

@transaction.atomic
def save_appointment(event):
    # Consistent resource locking serializes overlapping writes, including concurrent requests.
    get_user_model().objects.select_for_update().get(pk=event.agent_id)
    event.property = Property.objects.select_for_update().get(pk=event.property_id)
    from .models import Client
    Client.objects.select_for_update().get(pk=event.client_id)
    event.full_clean()
    if event.status == Appointment.Status.PLANNED:
        if event.property.status in [Property.Status.SOLD, Property.Status.ARCHIVED]:
            raise ValidationError('Нельзя назначить событие для проданного или архивного объекта.')
        conflicts = Appointment.objects.filter(status=Appointment.Status.PLANNED, starts_at__lt=event.ends_at, ends_at__gt=event.starts_at).exclude(pk=event.pk)
        if conflicts.filter(Q(agent_id=event.agent_id) | Q(property_id=event.property_id) | Q(client_id=event.client_id)).exists():
            raise ValidationError('В это время сотрудник, клиент или объект уже занят. Выберите другое время.')
    event.save()
    return event

@transaction.atomic
def save_deal(deal):
    # A completed sale is immutable. Correct errors in draft before completing.
    if deal.pk:
        previous = Deal.objects.select_for_update().get(pk=deal.pk)
        if previous.status == Deal.Status.COMPLETED:
            raise ValidationError('Завершённая сделка доступна только для просмотра.')
        if previous.property_id != deal.property_id:
            raise ValidationError('Объект существующей сделки менять нельзя. Отмените её и создайте новую.')
    prop = Property.objects.select_for_update().get(pk=deal.property_id)
    deal.full_clean()
    if deal.status != Deal.Status.CANCELLED and prop.status in [Property.Status.SOLD, Property.Status.ARCHIVED]:
        raise ValidationError('Объект продан или находится в архиве.')
    if deal.status == Deal.Status.COMPLETED:
        if Deal.objects.filter(property=prop, status=Deal.Status.COMPLETED).exclude(pk=deal.pk).exists():
            raise ValidationError('Для объекта уже существует завершённая сделка.')
        prop.status = Property.Status.SOLD
        prop.save(update_fields=['status', 'updated_at'])
        Appointment.objects.filter(property=prop, status=Appointment.Status.PLANNED).update(status=Appointment.Status.CANCELLED)
    deal.save()
    return deal

@transaction.atomic
def save_property(prop):
    if prop.pk:
        current = Property.objects.select_for_update().get(pk=prop.pk)
        if current.deals.filter(status=Deal.Status.COMPLETED).exists() and prop.status != Property.Status.SOLD:
            raise ValidationError('Объект с завершённой сделкой должен оставаться проданным.')
    prop.full_clean()
    prop.save()
    if prop.status in [Property.Status.SOLD, Property.Status.ARCHIVED]:
        prop.appointments.filter(status=Appointment.Status.PLANNED).update(status=Appointment.Status.CANCELLED)
    return prop
