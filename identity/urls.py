from django.urls import path
from . import views
from . import notification_views

from django.contrib.auth.views import PasswordResetConfirmView, PasswordResetCompleteView

urlpatterns = [
    path('notifications/', notification_views.notification_list, name='notification_list'),
    path('notifications/<int:notification_id>/', notification_views.notification_detail, name='notification_detail'),
    path('notifications/<int:notification_id>/read/', notification_views.notification_mark_read, name='notification_mark_read'),
    path('notifications/read-all/', notification_views.notifications_mark_all_read, name='notifications_mark_all_read'),
    path('signin/', views.signin, name='signin'),
    path('signup/', views.signup, name='signup'),
    path('invited-signup/<str:invite_token>/', views.invited_signup, name='user_invite'),
    
    path('signin-submit/', views.signin_submit, name='signin_submit'),
    path('signup-submit/', views.signup_submit, name='signup_submit'),
    path('signout/', views.logout_user, name='logout'),
    path('profile/', views.profile, name='identity_profile'),

    path('verify-email-sent/<str:token>/', views.verify_email_info, name='verify_email_info'),
    path('verify-email/<str:token>/', views.verify_email, name='verify_email'),
    path('voluntary-verification/', views.voluntaryVerification, name='voluntary-verification'),

    path('forgot-password/', views.password_reset.as_view(), name="password_reset"),
    path('password-reset-confirm/<uidb64>/<token>/', PasswordResetConfirmView.as_view(template_name="identity/password_reset_confirm.html"), name="password_reset_confirm"),
    path('password-reset-mail-sent/', views.passwordResetMailSent, name='passwordresetmailsent'),
    path('password-reset-complete/', PasswordResetCompleteView.as_view(template_name="identity/password_reset_complete.html"), name="password_reset_complete"),

    path('delegate-permission-scope/<uuid:uuid>/<str:event_name>/', views.delegate_permission_scope, name='delegate_permission_scope'),
    path('delegate-permission/<uuid:uuid>/<str:event_name>/', views.delegate_permission, name='delegate_permission'),

    path('manage-user-scope/<uuid:uuid>/<str:event_name>/<int:user_id>/', views.manage_user_scope, name='manage_user_scope'),
    path('manage-permission/<uuid:uuid>/<str:event_name>/<int:round_id>/<int:user_id>/', views.manage_permission, name='manage_permission'),

    path('revoke-scope/<uuid:uuid>/<str:event_name>/<int:user_id>/', views.revoke_scope, name='revoke_scope'),
    path('revoke-permission/<uuid:uuid>/<int:round_id>/<int:user_id>/', views.revoke_round_permission, name='revoke_permission'),

    path('auth-closed/', views.auth_closed, name='auth_closed'),

    # path('user-invite/<str:token>/', views.user_invite, name='user_invite'),

    path('permission-denied/', views.permission_denied, name='permission_denied'),
]
