def navigation(request):
    return {'nav_name': (request.resolver_match.url_name if request.resolver_match else ''), 'demo_mode': True}
