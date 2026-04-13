from django.apps import AppConfig


class OrchestrateConfig(AppConfig):
    name = 'orchestrate'

    def ready(self):
        import orchestrate.signals
