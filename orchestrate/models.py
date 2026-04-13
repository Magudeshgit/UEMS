from django.db import models


class ProgressionState(models.Model):
    registration = models.ForeignKey("participate.Registration", on_delete=models.CASCADE, related_name="progression_states")
    round = models.ForeignKey("provision.EventRound", on_delete=models.CASCADE, related_name="progression_states")
    status_choices = [
        ('QUALIFIED', 'Qualified'),
        ('ELIMINATED', 'Eliminated'),
        ('PENDING', 'Pending')
    ]
    status = models.CharField(max_length=255, choices=status_choices)
    attested_member = models.ForeignKey("identity.CustomUser", on_delete=models.RESTRICT, null=True, blank=True, related_name="attested_progressions")
    timestamp = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.registration.registrar.get_full_name()} - {self.round.round_name} - {self.status}"