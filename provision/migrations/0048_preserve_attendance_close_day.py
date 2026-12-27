from django.db import migrations


def preserve_close_day(apps, schema_editor):
    AttendanceConfiguration = apps.get_model("provision", "AttendanceConfiguration")
    queryset = AttendanceConfiguration.objects.using(schema_editor.connection.alias).only("pk", "attendance_window_close")
    for config in queryset.iterator():
        close = config.attendance_window_close
        if close is not None:
            config.attendance_window_close = close.replace(hour=23, minute=59, second=59, microsecond=999999)
            config.save(update_fields=["attendance_window_close"])


class Migration(migrations.Migration):
    dependencies = [
        ("provision", "0047_alter_attendanceconfiguration_attendance_window_close"),
    ]

    operations = [
        migrations.RunPython(preserve_close_day, migrations.RunPython.noop),
    ]
