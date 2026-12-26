from django.db import migrations


def normalize_permission_codes(apps, schema_editor):
    AccessControl = apps.get_model("identity", "AccessControl")
    ContentType = apps.get_model("contenttypes", "ContentType")
    aliases = {
        "update_event": "update_event_config",
        "delete_event": "delete_event_config",
        "create_track": "create_tracks",
        "create_round": "create_rounds",
    }
    for old_code, new_code in aliases.items():
        AccessControl.objects.filter(code_name=old_code).update(code_name=new_code)

    event_ct = ContentType.objects.filter(app_label="provision", model="event").first()
    if event_ct is not None:
        for row in AccessControl.objects.filter(code_name="create_track_config"):
            row.code_name = "create_tracks"
            row.content_type = event_ct
            row.object_id = row.event_id
            row.save(update_fields=["code_name", "content_type", "object_id"])
    else:
        AccessControl.objects.filter(code_name="create_track_config").update(code_name="create_tracks")

    EventRound = apps.get_model("provision", "EventRound")
    track_ct = ContentType.objects.filter(app_label="provision", model="eventtrack").first()
    if track_ct is not None:
        for row in AccessControl.objects.filter(code_name="create_round_config"):
            row.code_name = "create_rounds"
            round_obj = EventRound.objects.filter(pk=row.object_id).first()
            if round_obj is not None:
                row.content_type = track_ct
                row.object_id = round_obj.track_id
                row.save(update_fields=["code_name", "content_type", "object_id"])
            else:
                row.save(update_fields=["code_name"])
    else:
        AccessControl.objects.filter(code_name="create_round_config").update(code_name="create_rounds")


class Migration(migrations.Migration):
    dependencies = [("identity", "0030_notification_emaillog")]
    operations = [migrations.RunPython(normalize_permission_codes, migrations.RunPython.noop)]
