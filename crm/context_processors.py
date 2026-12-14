from .models import AgencySettings


def agency_name():
    return AgencySettings.objects.filter(pk=1).values_list('name', flat=True).first() or 'Квартал'


def navigation(request):
    return {
        'nav_name': request.resolver_match.url_name if request.resolver_match else '',
        'agency_name': agency_name,
        'demo_mode': True,
    }
