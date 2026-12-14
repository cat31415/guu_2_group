from decimal import Decimal, ROUND_HALF_UP
from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator, MaxValueValidator, RegexValidator
from django.db import models
from django.db.models import Q, F
from django.urls import reverse
from django.utils import timezone

PERCENT = [MinValueValidator(Decimal('0')), MaxValueValidator(Decimal('100'))]
POSITIVE = [MinValueValidator(Decimal('0.01'))]

def commission(amount, rate):
    """Rubles to kopecks, half up. No binary float in the calculation."""
    return (Decimal(str(amount)) * Decimal(str(rate)) / Decimal('100')).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)

class AgencySettings(models.Model):
    name = models.CharField('Название агентства', max_length=100, default='Квартал')
    commission_rate = models.DecimalField('Ставка комиссии по умолчанию, %', max_digits=5, decimal_places=2, default=Decimal('2.50'), validators=PERCENT)

    class Meta:
        verbose_name = 'Настройки агентства'
        constraints = [models.CheckConstraint(condition=Q(commission_rate__gte=0, commission_rate__lte=100), name='agency_rate_range')]

    @classmethod
    def current(cls):
        return cls.objects.get_or_create(pk=1)[0]

class Property(models.Model):
    version = models.PositiveBigIntegerField(default=1, editable=False)

    class Kind(models.TextChoices):
        APARTMENT = 'apartment', 'Квартира'
        HOUSE = 'house', 'Дом'
        COMMERCIAL = 'commercial', 'Коммерческая'
        LAND = 'land', 'Участок'
    class Status(models.TextChoices):
        ACTIVE = 'active', 'В продаже'
        RESERVED = 'reserved', 'Забронирован'
        SOLD = 'sold', 'Продан'
        ARCHIVED = 'archived', 'В архиве'

    title = models.CharField('Название', max_length=160)
    address = models.CharField('Адрес', max_length=250)
    district = models.CharField('Район', max_length=100, blank=True)
    latitude = models.DecimalField('Широта', max_digits=9, decimal_places=6, blank=True, null=True, validators=[MinValueValidator(-90), MaxValueValidator(90)])
    longitude = models.DecimalField('Долгота', max_digits=9, decimal_places=6, blank=True, null=True, validators=[MinValueValidator(-180), MaxValueValidator(180)])
    kind = models.CharField('Тип', max_length=20, choices=Kind.choices, default=Kind.APARTMENT)
    area = models.DecimalField('Площадь, м²', max_digits=10, decimal_places=2, validators=POSITIVE)
    rooms = models.PositiveSmallIntegerField('Комнат (0 — студия)', default=1, validators=[MaxValueValidator(100)])
    floor = models.PositiveSmallIntegerField('Этаж', blank=True, null=True, validators=[MaxValueValidator(200)])
    price = models.DecimalField('Цена, ₽', max_digits=14, decimal_places=2, validators=POSITIVE)
    status = models.CharField('Статус', max_length=15, choices=Status.choices, default=Status.ACTIVE)
    description = models.TextField('Описание', blank=True)
    agent = models.ForeignKey(settings.AUTH_USER_MODEL, verbose_name='Ответственный', on_delete=models.PROTECT, related_name='properties')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at', '-pk']
        verbose_name = 'Объект'
        verbose_name_plural = 'Объекты'
        constraints = [
            models.CheckConstraint(condition=Q(price__gt=0, area__gt=0), name='property_positive_values'),
            models.CheckConstraint(condition=Q(latitude__isnull=True, longitude__isnull=True) | Q(latitude__isnull=False, longitude__isnull=False, latitude__gte=-90, latitude__lte=90, longitude__gte=-180, longitude__lte=180), name='property_coordinates_pair'),
        ]

    def clean(self):
        if (self.latitude is None) != (self.longitude is None):
            raise ValidationError('Укажите обе координаты или оставьте оба поля пустыми.')

    def __str__(self):
        return self.title

    def get_absolute_url(self):
        return reverse('property_detail', args=[self.pk])

class PropertyPhoto(models.Model):
    property = models.ForeignKey(Property, related_name='photos', on_delete=models.CASCADE)
    image = models.ImageField('Фотография', upload_to='properties/%Y/%m/')
    caption = models.CharField('Описание', max_length=150, blank=True)

    class Meta:
        ordering = ['pk']

    def get_absolute_url(self):
        return reverse('photo', args=[self.pk])

class Client(models.Model):
    version = models.PositiveBigIntegerField(default=1, editable=False)

    class Status(models.TextChoices):
        NEW = 'new', 'Новый'
        ACTIVE = 'active', 'В работе'
        CLOSED = 'closed', 'Завершён'

    name = models.CharField('Имя клиента', max_length=160)
    phone = models.CharField('Телефон', max_length=30, validators=[
        RegexValidator(r'^\+?[\d ()-]+\Z', 'Допустимы цифры, пробелы, скобки, дефисы и плюс в начале.'),
        RegexValidator(r'(?:\D*\d){7}', 'В номере должно быть не менее 7 цифр.'),
    ])
    email = models.EmailField('Электронная почта', blank=True)
    request = models.TextField('Запрос клиента', blank=True)
    budget = models.DecimalField('Бюджет, ₽', max_digits=14, decimal_places=2, blank=True, null=True, validators=POSITIVE)
    status = models.CharField('Статус', max_length=10, choices=Status.choices, default=Status.NEW)
    agent = models.ForeignKey(settings.AUTH_USER_MODEL, verbose_name='Ответственный', on_delete=models.PROTECT, related_name='clients')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['name', 'pk']
        verbose_name = 'Клиент'
        constraints = [models.CheckConstraint(condition=Q(budget__isnull=True) | Q(budget__gt=0), name='client_positive_budget')]

    def __str__(self):
        return self.name

    def get_absolute_url(self):
        return reverse('client_detail', args=[self.pk])

class Interaction(models.Model):
    class Kind(models.TextChoices):
        CALL = 'call', 'Звонок'
        MEETING = 'meeting', 'Встреча'
        NOTE = 'note', 'Заметка'

    client = models.ForeignKey(Client, on_delete=models.PROTECT, related_name='interactions')
    kind = models.CharField('Тип', max_length=10, choices=Kind.choices, default=Kind.CALL)
    occurred_at = models.DateTimeField('Дата и время', default=timezone.now)
    text = models.TextField('Содержание')
    author = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)

    class Meta:
        ordering = ['-occurred_at', '-pk']
        verbose_name = 'Взаимодействие'

class Appointment(models.Model):
    MIN_YEAR = 2000
    MAX_YEAR = 2100
    version = models.PositiveBigIntegerField(default=1, editable=False)

    class Kind(models.TextChoices):
        SHOWING = 'showing', 'Показ'
        SIGNING = 'signing', 'Запланированная сделка'
    class Status(models.TextChoices):
        PLANNED = 'planned', 'Запланирован'
        DONE = 'done', 'Проведён'
        CANCELLED = 'cancelled', 'Отменён'

    kind = models.CharField('Событие', max_length=10, choices=Kind.choices, default=Kind.SHOWING)
    property = models.ForeignKey(Property, verbose_name='Объект', on_delete=models.PROTECT, related_name='appointments')
    client = models.ForeignKey(Client, verbose_name='Клиент', on_delete=models.PROTECT, related_name='appointments')
    agent = models.ForeignKey(settings.AUTH_USER_MODEL, verbose_name='Ответственный', on_delete=models.PROTECT, related_name='appointments')
    starts_at = models.DateTimeField('Начало')
    ends_at = models.DateTimeField('Окончание')
    status = models.CharField('Статус', max_length=10, choices=Status.choices, default=Status.PLANNED)
    notes = models.TextField('Примечание', blank=True)

    class Meta:
        ordering = ['starts_at', 'pk']
        verbose_name = 'Событие'
        constraints = [models.CheckConstraint(condition=Q(ends_at__gt=F('starts_at')), name='appointment_time_order')]

    def clean(self):
        errors = {}
        for field in ('starts_at', 'ends_at'):
            value = getattr(self, field)
            if value is not None:
                day = timezone.localdate(value) if timezone.is_aware(value) else value.date()
                if not self.MIN_YEAR <= day.year <= self.MAX_YEAR:
                    errors[field] = f'Выберите дату с {self.MIN_YEAR} по {self.MAX_YEAR} год.'
        if self.starts_at and self.ends_at and self.ends_at <= self.starts_at:
            errors.setdefault('ends_at', 'Окончание должно быть позже начала.')
        if errors:
            raise ValidationError(errors)

    def get_absolute_url(self):
        return reverse('appointment_detail', args=[self.pk])

class Deal(models.Model):
    version = models.PositiveBigIntegerField(default=1, editable=False)

    class Status(models.TextChoices):
        DRAFT = 'draft', 'Подготовка'
        SIGNED = 'signed', 'Подписана'
        COMPLETED = 'completed', 'Завершена'
        CANCELLED = 'cancelled', 'Отменена'

    property = models.ForeignKey(Property, verbose_name='Объект', on_delete=models.PROTECT, related_name='deals')
    client = models.ForeignKey(Client, verbose_name='Клиент', on_delete=models.PROTECT, related_name='deals')
    agent = models.ForeignKey(settings.AUTH_USER_MODEL, verbose_name='Ответственный', on_delete=models.PROTECT, related_name='deals')
    amount = models.DecimalField('Сумма сделки, ₽', max_digits=14, decimal_places=2, validators=POSITIVE)
    date = models.DateField('Дата сделки', default=timezone.localdate)
    status = models.CharField('Статус', max_length=12, choices=Status.choices, default=Status.DRAFT)
    rate = models.DecimalField('Ставка комиссии, %', max_digits=5, decimal_places=2, validators=PERCENT)
    commission_amount = models.DecimalField('Комиссия, ₽', max_digits=14, decimal_places=2, default=0, editable=False)
    notes = models.TextField('Примечание', blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-date', '-pk']
        verbose_name = 'Сделка'
        constraints = [
            models.CheckConstraint(condition=Q(amount__gt=0, rate__gte=0, rate__lte=100, commission_amount__gte=0), name='deal_positive_values'),
            models.UniqueConstraint(
                fields=['property'], condition=Q(status='completed'),
                name='one_completed_deal_per_property',
                violation_error_message='Объект уже продан. Повторно завершить продажу нельзя.',
            ),
        ]

    def save(self, *args, **kwargs):
        self.commission_amount = commission(self.amount, self.rate)
        if kwargs.get('update_fields') is not None:
            kwargs['update_fields'] = set(kwargs['update_fields']) | {'commission_amount'}
        super().save(*args, **kwargs)

    def get_absolute_url(self):
        return reverse('deal_detail', args=[self.pk])
