from django.urls import path
from . import views

urlpatterns = [
    path('dashboard/', views.dashboard, name='participant_dashboard'),
    path('events/', views.event_discovery, name='event_discovery'),
    path('event-detail/<uuid:uuid>/<str:event_name>/', views.event_detail, name='event_detail'),
    path('round/<int:round_id>/register/', views.register_individual, name='register_individual'),
]
