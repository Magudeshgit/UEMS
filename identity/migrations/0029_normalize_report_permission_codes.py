from django.db import migrations


def normalize_report_codes(apps, schema_editor):
    AccessControl = apps.get_model("identity", "AccessControl")
    reports = {
        "event": "event", "attendance": "attendance",
        "evaluation": "evaluation", "file_submission": "file_submission",
    }
    for suffix, _model in reports.items():
        for action in ("read", "download"):
            AccessControl.objects.filter(
                name__iexact=f"CAN {action} ACCESS",
                content_type__model="eventround",
            ).update(code_name=f"{action}_{suffix}_report")


def reverse_report_codes(apps, schema_editor):
    AccessControl = apps.get_model("identity", "AccessControl")
    for suffix in ("event", "attendance", "evaluation", "file_submission"):
        for action in ("read", "download"):
            AccessControl.objects.filter(code_name=f"{action}_{suffix}_report").update(
                code_name=f"{action}_access"
            )


class Migration(migrations.Migration):
    dependencies = [("identity", "0028_remove_accesscontrolmap_user_invite_and_more")]
    operations = [migrations.RunPython(normalize_report_codes, reverse_report_codes)]
