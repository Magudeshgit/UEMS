from django.urls import path
from . import views

urlpatterns = [
    path('submission/<int:requirement_id>/', views.file_submission, name='file_submission'),
    path('dashboard/', views.dashboard, name='participant_dashboard'),
    path('registrations/', views.registrations_page, name='participant_registrations'),
    path('teams/', views.teams_page, name='participant_teams'),
    path('events/', views.event_discovery, name='event_discovery'),
    path('event-detail/<uuid:uuid>/<str:event_name>/', views.event_detail, name='event_detail'),
    path('round/<int:round_id>/registration/', views.registration_start, name='registration_start'),
    path('round/<int:round_id>/register/', views.register_individual, name='register_individual'),
    path('round/<int:round_id>/submissions/', views.participant_submissions, name='participant_submissions'),
    path('round/<int:round_id>/results/', views.participant_results, name='participant_results'),
    path('registration/<int:registration_id>/cancel/', views.cancel_participant_registration, name='cancel_participant_registration'),
    path('round/<int:round_id>/team-request/', views.create_team_registration_request, name='create_team_registration_request'),
    path('team-request/<int:request_id>/cancel/', views.cancel_team_registration_request, name='cancel_team_registration_request'),
    path('team-request/<int:request_id>/invite/<int:invite_id>/', views.update_team_registration_invite, name='update_team_registration_invite'),
    path('team-invite/<str:token>/', views.respond_registration_invite, name='respond_registration_invite'),
]
