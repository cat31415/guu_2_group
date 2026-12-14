"""Mutations of related records go through these transactional services."""
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import F, Q
from .models import Appointment, Client, Deal, Property


def lock_for_edit(record):
    current = type(record).objects.select_for_update().get(pk=record.pk)
    if record.version != current.version:
        raise ValidationError(
            'Запись уже изменена. Ваши правки не сохранены. Откройте актуальную карточку '
            'и сверьте изменения перед повторным вводом.'
        )
    return current


def save_versioned(record):
    if record.pk:
        record.version += 1
    record.save()


def cancel_planned_events(prop):
    prop.appointments.filter(status=Appointment.Status.PLANNED).update(
        status=Appointment.Status.CANCELLED, version=F('version') + 1,
    )


@transaction.atomic
def save_client(client):
    if client.pk:
        lock_for_edit(client)
    client.full_clean()
    save_versioned(client)
    return client


@transaction.atomic
def save_appointment(event):
    # Consistent resource locking serializes overlapping writes, including concurrent requests.
    get_user_model().objects.select_for_update().get(pk=event.agent_id)
    event.property = Property.objects.select_for_update().get(pk=event.property_id)
    Client.objects.select_for_update().get(pk=event.client_id)
    if event.pk:
        lock_for_edit(event)
    event.full_clean()
    if event.status == Appointment.Status.PLANNED:
        if event.property.status in [Property.Status.SOLD, Property.Status.ARCHIVED]:
            raise ValidationError('Нельзя назначить событие для проданного или архивного объекта.')
        conflicts = Appointment.objects.filter(status=Appointment.Status.PLANNED, starts_at__lt=event.ends_at, ends_at__gt=event.starts_at).exclude(pk=event.pk)
        if conflicts.filter(Q(agent_id=event.agent_id) | Q(property_id=event.property_id) | Q(client_id=event.client_id)).exists():
            raise ValidationError('В это время сотрудник, клиент или объект уже занят. Выберите другое время.')
    save_versioned(event)
    return event

@transaction.atomic
def save_deal(deal):
    # A completed sale is immutable. Correct errors in draft before completing.
    if deal.pk:
        previous = lock_for_edit(deal)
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
        prop.version += 1
        prop.save(update_fields=['status', 'updated_at', 'version'])
        cancel_planned_events(prop)
    save_versioned(deal)
    return deal

@transaction.atomic
def save_property(prop):
    if prop.pk:
        current = lock_for_edit(prop)
        if current.deals.filter(status=Deal.Status.COMPLETED).exists() and prop.status != Property.Status.SOLD:
            raise ValidationError('Объект с завершённой сделкой должен оставаться проданным.')
    prop.full_clean()
    save_versioned(prop)
    if prop.status in [Property.Status.SOLD, Property.Status.ARCHIVED]:
        cancel_planned_events(prop)
    return prop
