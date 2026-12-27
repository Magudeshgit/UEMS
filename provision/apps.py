from django.apps import AppConfig


class ProvisionConfig(AppConfig):
    name = 'provision'

    def ready(self):
        from django.conf import settings

        settings.CELERY_BEAT_SCHEDULE.setdefault("cleanup-unconfirmed-uploads", {
            "task": "provision.tasks.cleanup_unconfirmed_uploads",
            "schedule": 3600.0,
        })
