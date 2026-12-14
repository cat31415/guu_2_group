from django.conf import settings
from django.core.exceptions import TooManyFilesSent
from django.shortcuts import render
from django.utils.deprecation import MiddlewareMixin


class PhotoLimitMiddleware(MiddlewareMixin):
    """Catch the multipart parser limit before CSRF reads request.POST."""

    def process_view(self, request, view_func, view_args, view_kwargs):
        if request.method != 'POST' or request.content_type != 'multipart/form-data':
            return None
        if request.resolver_match.url_name not in ('property_create', 'property_edit'):
            return None
        try:
            request.FILES
        except TooManyFilesSent:
            return render(request, 'crm/photo_limit.html', {
                'page_title': 'Слишком много фотографий',
                'limit': settings.CRM_MAX_PHOTOS,
            }, status=400)
