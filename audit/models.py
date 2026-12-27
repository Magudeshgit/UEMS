from django.db import models


class AuditEntry(models.Model):
    actor = models.ForeignKey("identity.CustomUser", on_delete=models.PROTECT, null=True, blank=True, related_name="audit_entries")
    action = models.CharField(max_length=100)
    object_type = models.CharField(max_length=100)
    object_id = models.CharField(max_length=64)
    event = models.ForeignKey("provision.Event", on_delete=models.CASCADE, related_name="audit_entries")
    data = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ("-created_at", "-pk")
        indexes = [models.Index(fields=("event", "created_at"), name="audit_event_created_idx")]

    def __str__(self):
        return f"{self.action} {self.object_type}:{self.object_id}"
