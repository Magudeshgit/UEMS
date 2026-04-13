from django.urls import path
from . import views

urlpatterns = [
    path('dashboard/', views.dashboard, name='participant_dashboard'),
    path('event-detail/<uuid:uuid>/<str:event_name>/', views.event_detail, name='event_detail'),
]