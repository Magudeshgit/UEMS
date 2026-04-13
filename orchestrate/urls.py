from django.urls import path
from . import views

urlpatterns = [
    path('dashboard/', views.dashboard, name='orchestrate_dashboard'),
    path('create-event/', views.create_event, name='create_event'),
    path('edit-event/<uuid:uuid>/<str:event_name>/', views.edit_event, name='edit_event'),
    path('event-dashboard/<uuid:uuid>/<str:event_name>/', views.event_dashboard, name='event_dashboard'),
    path('delete-event/<uuid:uuid>/<str:event_name>/', views.delete_event, name='delete_event'),
    
    path('create-round/<uuid:uuid>/<int:track_id>/', views.create_round, name='create_round'),
    path('edit-round/<uuid:uuid>/<int:round_id>/', views.edit_round, name='edit_round'),
    path('delete-round/<uuid:uuid>/<int:round_id>/', views.delete_round, name='delete_round'),

    path('create-track/<uuid:uuid>', views.create_track, name='create_track'),
    path('edit-track/<uuid:uuid>/<int:track_id>/', views.edit_track, name='edit_track'),
    path('delete-track/<uuid:uuid>/<int:track_id>/', views.delete_track, name='delete_track'),

    path('manage-access/<uuid:uuid>/<str:event_name>/', views.manage_access, name='manage_access'),

    path('registration-configuration/<uuid:uuid>/<str:event_name>/', views.registration_configuration, name='registration_configuration'),
        path('registration-configuration/<uuid:uuid>/<str:event_name>/create/', views.create_registration_config, name='create_registration_config'),
    path('registration-configuration/<uuid:uuid>/<str:event_name>/edit/<int:config_id>/', views.edit_registration_config, name='edit_registration_config'),
]