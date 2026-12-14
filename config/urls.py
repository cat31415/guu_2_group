from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.contrib.auth import views as auth
from django.urls import include, path

urlpatterns = [
    path('admin/', admin.site.urls),
    path('login/', auth.LoginView.as_view(template_name='registration/login.html'), name='login'),
    path('logout/', auth.LogoutView.as_view(), name='logout'),
    path('account/password/', auth.PasswordChangeView.as_view(template_name='crm/password.html', success_url='/'), name='password_change'),
    path('', include('crm.urls')),
]
# Authenticated media streaming is handled by crm.views.photo, never a public /media/ route.
