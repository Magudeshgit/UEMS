from django.urls import path
from . import views
from . import judging_views
from . import results_views
from . import cohort_views, attendance_views
from . import report_views

urlpatterns = [
    path('results/<uuid:uuid>/<str:event_name>/round/<int:round_id>/', results_views.round_results, name='round_results'),
    path('judging/', judging_views.judging_dashboard, name='judging_dashboard'),
    path('judging/panel/<int:panel_id>/registration/<int:registration_id>/', judging_views.judge_registration, name='judge_registration'),
    path('reports/<uuid:uuid>/<str:event_name>/<str:report_type>/', report_views.event_report, name='event_report'),
    path('cohorts/<uuid:uuid>/<str:event_name>/', cohort_views.cohort_list, name='cohort_list'),
    path('cohorts/<uuid:uuid>/<str:event_name>/create/', cohort_views.cohort_create, name='cohort_create'),
    path('cohorts/<uuid:uuid>/<str:event_name>/search/', cohort_views.cohort_search, name='cohort_search'),
    path('cohorts/<uuid:uuid>/<str:event_name>/<int:cohort_id>/update/', cohort_views.cohort_update, name='cohort_update'),
    path('cohorts/<uuid:uuid>/<str:event_name>/<int:cohort_id>/delete/', cohort_views.cohort_delete, name='cohort_delete'),
    path('attendance/<uuid:uuid>/<str:event_name>/', attendance_views.attendance_configuration, name='attendance_configuration'),
    path('attendance/<uuid:uuid>/<str:event_name>/round/<int:round_id>/configure/', attendance_views.attendance_configure, name='attendance_configure'),
    path('attendance/<uuid:uuid>/<str:event_name>/round/<int:round_id>/delete/', attendance_views.attendance_delete, name='attendance_delete'),
    path('attendance/<uuid:uuid>/<str:event_name>/round/<int:round_id>/mark/', attendance_views.attendance_marking, name='attendance_marking'),
    path('attendance/<uuid:uuid>/<str:event_name>/round/<int:round_id>/mark/action/', attendance_views.attendance_mark, name='attendance_mark'),
    path('dashboard/', views.dashboard, name='orchestrate_dashboard'),
    path('create-event/', views.create_event, name='create_event'),
    path('edit-event/<uuid:uuid>/<str:event_name>/', views.edit_event, name='edit_event'),
    path('event-dashboard/<uuid:uuid>/<str:event_name>/', views.event_dashboard, name='event_dashboard'),
    path('delete-event/<uuid:uuid>/<str:event_name>/', views.delete_event, name='delete_event'),
    path('publish-event/<uuid:uuid>/<str:event_name>/', views.publish_event, name='publish_event'),
    
    path('create-round/<uuid:uuid>/<int:track_id>/', views.create_round, name='create_round'),
    path('edit-round/<uuid:uuid>/<int:round_id>/', views.edit_round, name='edit_round'),
    path('delete-round/<uuid:uuid>/<int:round_id>/', views.delete_round, name='delete_round'),

    path('create-track/<uuid:uuid>', views.create_track, name='create_track'),
    path('edit-track/<uuid:uuid>/<int:track_id>/', views.edit_track, name='edit_track'),
    path('delete-track/<uuid:uuid>/<int:track_id>/', views.delete_track, name='delete_track'),

    path('manage-access/<uuid:uuid>/<str:event_name>/', views.manage_access, name='manage_access'),

    path('registration-configuration/<uuid:uuid>/<str:event_name>/', views.registration_configuration, name='registration_configuration'),
    path('registrations/<uuid:uuid>/<str:event_name>/round/<int:round_id>/', views.organizer_registration_list, name='organizer_registration_list'),
    path('registration-configuration/<uuid:uuid>/<str:event_name>/create/', views.create_registration_config, name='create_registration_config'),
    path('registration-configuration/<uuid:uuid>/<str:event_name>/edit/<int:round_id>/<int:config_id>/', views.edit_registration_config, name='edit_registration_config'),
    path('registration-configuration/<uuid:uuid>/<str:event_name>/delete/<int:round_id>/<int:config_id>/', views.delete_registration_config, name='delete_registration_config'),

    path('jury-panel/<uuid:uuid>/<str:event_name>/', views.jury_panel_list, name='jury_panel_list'),
    path('jury-panel/<uuid:uuid>/<str:event_name>/create/', views.create_jury_config, name='create_jury_config'),
    path('jury-panel/<uuid:uuid>/<str:event_name>/edit/<int:round_id>/<int:config_id>/', views.edit_jury_config, name='edit_jury_config'),
    path('jury-panel/<uuid:uuid>/<str:event_name>/delete/<int:round_id>/<int:config_id>/', views.delete_jury_config, name='delete_jury_config'),

    path('evaluation-templates/<uuid:uuid>/<str:event_name>/', views.evaluation_template_list, name='evaluation_template_list'),
    path('evaluation-templates/<uuid:uuid>/<str:event_name>/create/', views.create_evaluation_template, name='create_evaluation_template'),
    path('evaluation-templates/<uuid:uuid>/<str:event_name>/edit/<int:template_id>/', views.edit_evaluation_template, name='edit_evaluation_template'),
    path('evaluation-templates/<uuid:uuid>/<str:event_name>/delete/<int:template_id>/', views.delete_evaluation_template, name='delete_evaluation_template'),

    path('team-configuration/<uuid:uuid>/<str:event_name>/', views.team_configuration_list, name='team_configuration_list'),
    path('team-configuration/<uuid:uuid>/<str:event_name>/create/', views.create_team_config, name='create_team_config'),
    path('team-configuration/<uuid:uuid>/<str:event_name>/edit/<int:config_id>/', views.edit_team_config, name='edit_team_config'),
    path('team-configuration/<uuid:uuid>/<str:event_name>/delete/<int:config_id>/', views.delete_team_config, name='delete_team_config'),
    path('file-submission/<uuid:uuid>/<str:event_name>/', views.file_submission_list, name='file_submission_list'),
    path('file-submission/<uuid:uuid>/<str:event_name>/create/', views.create_file_submission, name='create_file_submission'),
    path('file-submission/<uuid:uuid>/<str:event_name>/edit/<int:round_id>/<int:config_id>/', views.edit_file_submission, name='edit_file_submission'),
    path('file-submission/<uuid:uuid>/<str:event_name>/delete/<int:round_id>/<int:config_id>/', views.delete_file_submission, name='delete_file_submission'),

    path('test-email/', views.testemail, name="testemail")
]
