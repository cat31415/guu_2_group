import uuid
from django import forms
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.utils import timezone
from .models import AgencySettings, Property, Client, Interaction, Appointment, Deal

class MultipleImageInput(forms.ClearableFileInput):
    allow_multiple_selected = True

class MultipleImageField(forms.ImageField):
    widget = MultipleImageInput

    def clean(self, data, initial=None):
        if not data:
            return []
        items = data if isinstance(data, (list, tuple)) else [data]
        if len(items) > 10:
            raise ValidationError('За один раз можно загрузить не более 10 фотографий.')
        cleaned = []
        for item in items:
            if item.size > 5 * 1024 * 1024:
                raise ValidationError('Каждая фотография должна быть не больше 5 МБ.')
            result = super().clean(item, initial)
            fmt = result.image.format
            if fmt not in {'JPEG', 'PNG', 'WEBP'}:
                raise ValidationError('Допустимы фотографии JPEG, PNG и WebP.')
            if result.image.width * result.image.height > 24_000_000:
                raise ValidationError('Фотография должна содержать не более 24 мегапикселей.')
            result.name = f'{uuid.uuid4().hex}.{dict(JPEG="jpg", PNG="png", WEBP="webp")[fmt]}'
            cleaned.append(result)
        return cleaned

class StyledForm(forms.ModelForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if 'agent' in self.fields:
            current = getattr(self.instance, 'agent_id', None)
            from django.db.models import Q
            self.fields['agent'].queryset = get_user_model().objects.filter(Q(is_active=True) | Q(pk=current)).order_by('first_name', 'username')
            self.fields['agent'].label_from_instance = lambda u: u.get_full_name() or u.username
        for field in self.fields.values():
            if isinstance(field.widget, forms.Textarea):
                field.widget.attrs['rows'] = 4
            if isinstance(field, forms.DecimalField):
                field.widget.attrs['step'] = str(10 ** -field.decimal_places)

class PropertyForm(StyledForm):
    photos = MultipleImageField(label='Фотографии', required=False, help_text='JPEG, PNG, WebP. До 10 файлов по 5 МБ и до 24 Мп каждый.', widget=MultipleImageInput(attrs={'accept':'image/jpeg,image/png,image/webp'}))

    class Meta:
        model = Property
        fields = ['title', 'address', 'district', 'kind', 'area', 'rooms', 'floor', 'price', 'status', 'agent', 'latitude', 'longitude', 'description']
        help_texts = {'latitude': 'Например: 55.751244. Координаты можно оставить пустыми.', 'longitude': 'Например: 37.618423. Указывайте обе координаты.'}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance.pk and self.instance.status == Property.Status.SOLD:
            self.fields['status'].disabled = True
        else:
            self.fields['status'].choices = [(k,v) for k,v in Property.Status.choices if k != Property.Status.SOLD]

class ClientForm(StyledForm):
    class Meta:
        model = Client
        fields = ['name', 'phone', 'email', 'status', 'budget', 'agent', 'request']

class InteractionForm(StyledForm):
    class Meta:
        model = Interaction
        fields = ['kind', 'occurred_at', 'text']
        widgets = {'occurred_at': forms.DateTimeInput(format='%Y-%m-%dT%H:%M', attrs={'type':'datetime-local'})}

class AppointmentForm(StyledForm):
    class Meta:
        model = Appointment
        fields = ['kind', 'property', 'client', 'agent', 'starts_at', 'ends_at', 'status', 'notes']
        widgets = {k: forms.DateTimeInput(format='%Y-%m-%dT%H:%M', attrs={'type':'datetime-local'}) for k in ['starts_at','ends_at']}

class DealForm(StyledForm):
    class Meta:
        model = Deal
        fields = ['property', 'client', 'agent', 'amount', 'date', 'status', 'rate', 'notes']
        widgets = {'date': forms.DateInput(format='%Y-%m-%d', attrs={'type':'date'})}
        help_texts = {'rate': 'Ставка сохраняется в сделке. Округление комиссии до копеек, половина вверх.'}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if not self.instance.pk:
            self.fields['rate'].initial = AgencySettings.current().commission_rate
        else:
            self.fields['property'].disabled = True

class SettingsForm(StyledForm):
    class Meta:
        model = AgencySettings
        fields = ['name', 'commission_rate']
