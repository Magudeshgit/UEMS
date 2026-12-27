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

    class Meta:
        constraints = [models.UniqueConstraint(
            fields=("registration", "round"), name="uniq_progression_registration_round",
        )]

    def __str__(self):
        return f"{self.registration.registrar.get_full_name()} - {self.round.round_name} - {self.status}"


class Evaluation(models.Model):
    class Status(models.TextChoices):
        DRAFT = "DRAFT", "Draft"
        SUBMITTED = "SUBMITTED", "Submitted"

    panel = models.ForeignKey("provision.JuryPanelConfiguration", on_delete=models.PROTECT, related_name="evaluations")
    juror = models.ForeignKey("identity.CustomUser", on_delete=models.PROTECT, related_name="evaluations")
    registration = models.ForeignKey("participate.Registration", on_delete=models.CASCADE, related_name="evaluations")
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.DRAFT)
    comment = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [models.UniqueConstraint(
            fields=("panel", "juror", "registration"), name="uniq_panel_juror_registration_evaluation",
        )]


class EvaluationScore(models.Model):
    evaluation = models.ForeignKey(Evaluation, on_delete=models.CASCADE, related_name="scores")
    criteria = models.ForeignKey("provision.EvaluationCriteria", on_delete=models.PROTECT, related_name="evaluation_scores")
    score = models.PositiveIntegerField()

    class Meta:
        constraints = [models.UniqueConstraint(
            fields=("evaluation", "criteria"), name="uniq_evaluation_criteria_score",
        )]


class ResultPublicationAudit(models.Model):
    class Action(models.TextChoices):
        PUBLISHED = "PUBLISHED", "Published"
        UNPUBLISHED = "UNPUBLISHED", "Unpublished"

    round = models.ForeignKey("provision.EventRound", on_delete=models.CASCADE, related_name="result_publication_audits")
    actor = models.ForeignKey("identity.CustomUser", on_delete=models.PROTECT, related_name="result_publication_actions")
    action = models.CharField(max_length=16, choices=Action.choices)
    created_at = models.DateTimeField(auto_now_add=True)
