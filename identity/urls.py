from django.urls import path
from . import views

from django.contrib.auth.views import PasswordResetConfirmView, PasswordResetCompleteView

urlpatterns = [
    path('signin/', views.signin, name='signin'),
    path('signup/', views.signup, name='signup'),
    path('signin-submit/', views.signin_submit, name='signin_submit'),
    path('signup-submit/', views.signup_submit, name='signup_submit'),

    path('verify-email-sent/<str:user_id>/', views.verify_email_info, name='verify_email_info'),
    path('verify-email/<str:token>/', views.verify_email, name='verify_email'),

    path('forgot-password/', views.password_reset.as_view(), name="password_reset"),
    path('password-reset-confirm/<uidb64>/<token>/', PasswordResetConfirmView.as_view(template_name="identity/password_reset_confirm.html"), name="password_reset_confirm"),
    path('password-reset-mail-sent/', views.passwordResetMailSent, name='passwordresetmailsent'),
    path('password-reset-complete/', PasswordResetCompleteView.as_view(template_name="identity/password_reset_complete.html"), name="password_reset_complete"),

    path('auth-closed/', views.auth_closed, name='auth_closed'),
]