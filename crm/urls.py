from django.urls import path
from . import views

urlpatterns=[
    path('',views.dashboard,name='dashboard'),
    path('properties/',views.property_list,name='property_list'),
    path('properties/new/',views.property_form,name='property_create'),
    path('properties/<int:pk>/',views.property_detail,name='property_detail'),
    path('properties/<int:pk>/edit/',views.property_form,name='property_edit'),
    path('photos/<int:pk>/',views.photo,name='photo'),
    path('photos/<int:pk>/delete/',views.photo_delete,name='photo_delete'),
    path('clients/',views.client_list,name='client_list'),
    path('clients/new/',views.client_form,name='client_create'),
    path('clients/<int:pk>/',views.client_detail,name='client_detail'),
    path('clients/<int:pk>/edit/',views.client_form,name='client_edit'),
    path('clients/<int:pk>/interactions/new/',views.interaction_form,name='interaction_create'),
    path('calendar/',views.calendar,name='calendar'),
    path('events/new/',views.appointment_form,name='appointment_create'),
    path('events/<int:pk>/',views.appointment_detail,name='appointment_detail'),
    path('events/<int:pk>/edit/',views.appointment_form,name='appointment_edit'),
    path('map/',views.map_view,name='map'),
    path('deals/',views.deal_list,name='deal_list'),
    path('deals/new/',views.deal_form,name='deal_create'),
    path('deals/<int:pk>/',views.deal_detail,name='deal_detail'),
    path('deals/<int:pk>/edit/',views.deal_form,name='deal_edit'),
    path('settings/',views.agency_settings,name='agency_settings'),
    path('health/',views.health,name='health'),
]
