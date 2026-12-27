"""
URL configuration for UEMS project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/6.0/topics/http/urls/
Examples:
Function views
    1. Add an import:  from my_app import views
    2. Add a URL to urlpatterns:  path('', views.home, name='home')
Class-based views
    1. Add an import:  from other_app.views import Home
    2. Add a URL to urlpatterns:  path('', Home.as_view(), name='home')
Including another URLconf
    1. Import the include() function: from django.urls import include, path
    2. Add a URL to urlpatterns:  path('blog/', include('blog.urls'))
"""
from django.contrib import admin
from django.urls import path, include
from django.conf import settings
from provision.apiView import presigned_url, user_autofill, create_evaluation_template_api
from django.shortcuts import redirect
from UEMS import errors, health


def redirect_to_home(request): return redirect('participant_dashboard')

urlpatterns = [
    path("healthz/live", health.live, name="health_live"),
    path("healthz/ready", health.ready, name="health_ready"),
    path('admin/', admin.site.urls),
    path('', redirect_to_home),
    path('identity/', include('identity.urls')),
    path('participation/', include('participate.urls')),
    path('orchestrate/', include('orchestrate.urls')),
    path('provision/', include('provision.urls')),
    path('audit/', include('audit.urls')),

    # Special Case API
    path('api/provision/presigned-url/', presigned_url),
    path('api/provision/user-autofill/', user_autofill),
    path('api/provision/evaluation-template/create/', create_evaluation_template_api),
]

if settings.DEBUG:
    from theme.views import styleguide
    urlpatterns.append(path('styleguide/', styleguide, name='styleguide'))

handler403 = errors.forbidden
handler404 = errors.not_found
handler500 = errors.server_error
