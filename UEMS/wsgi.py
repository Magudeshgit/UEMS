"""
WSGI config for UEMS project.

It exposes the WSGI callable as a module-level variable named ``application``.

For more information on this file, see
https://docs.djangoproject.com/en/6.0/howto/deployment/wsgi/
"""

import os

from django.core.wsgi import get_wsgi_application

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'UEMS.settings')

from UEMS.startup_diagnostics import log_dependency_status

application = get_wsgi_application()
log_dependency_status()
