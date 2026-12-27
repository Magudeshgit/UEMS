from django.db import transaction

from audit.services import record


@transaction.atomic
def delete_configuration(actor, config, *, action="configuration.delete"):
    config_type = config._meta.label_lower
    object_id = config.pk
    record(actor, action, config)
    config.delete()
    return config_type, object_id

