from decimal import Decimal, ROUND_HALF_UP

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.utils import timezone
from audit.services import record as audit_record

from orchestrate.models import Evaluation, EvaluationScore
from participate.models import Registration
from provision.models import JuryPanelConfiguration


def judging_window_open(panel, now=None):
    if panel.manual_override:
        return True
    now = now or timezone.now()
    return panel.judging_window_start <= now < panel.judging_window_end


@transaction.atomic
def save_evaluation(juror, panel, registration, scores, *, submitted=False, comment=""):
    panel = JuryPanelConfiguration.objects.select_for_update().select_related(
        "round__track__event", "evaluation_template",
    ).get(pk=panel.pk)
    if not panel.juries.filter(pk=juror.pk).exists():
        raise PermissionDenied("You are not assigned to this jury panel.")
    if not judging_window_open(panel):
        raise PermissionDenied("The judging window is closed.")
    if panel.evaluation_template_id is None:
        raise ValidationError("A jury panel needs an evaluation template before scoring.")
    registration = Registration.objects.filter(pk=registration.pk, round=panel.round).first()
    if registration is None:
        raise PermissionDenied("This registration does not belong to the panel round.")

    criteria = {criterion.pk: criterion for criterion in panel.evaluation_template.criteria.all()}
    if not criteria:
        raise ValidationError("The panel evaluation template has no criteria.")
    if not isinstance(scores, dict):
        raise ValidationError("Scores must be a mapping of criterion IDs to scores.")
    parsed = {}
    for criterion_id, raw_score in scores.items():
        try:
            criterion_id = int(criterion_id)
        except (TypeError, ValueError) as exc:
            raise ValidationError("A score criterion is invalid.") from exc
        criterion = criteria.get(criterion_id)
        if criterion is None:
            raise ValidationError("A score criterion is not part of this panel template.")
        if isinstance(raw_score, bool):
            raise ValidationError("Scores must be whole numbers within the criterion range.")
        try:
            score = int(raw_score)
        except (TypeError, ValueError) as exc:
            raise ValidationError("Scores must be whole numbers within the criterion range.") from exc
        if str(score) != str(raw_score).strip() or score < 0 or score > criterion.max_score:
            raise ValidationError(f"Score exceeds the maximum score of {criterion.max_score}.")
        parsed[criterion_id] = score

    evaluation, _ = Evaluation.objects.select_for_update().get_or_create(
        panel=panel, juror=juror, registration=registration,
    )
    existing = {row.criteria_id for row in evaluation.scores.all()}
    if submitted and existing | set(parsed) != set(criteria):
        raise ValidationError("Every criterion must have a score before submission.")
    if comment is None or not isinstance(comment, str):
        raise ValidationError("Comment must be text.")
    was_submitted = evaluation.status == Evaluation.Status.SUBMITTED
    evaluation.comment = comment.strip()
    evaluation.status = (
        Evaluation.Status.SUBMITTED
        if submitted or evaluation.status == Evaluation.Status.SUBMITTED
        else Evaluation.Status.DRAFT
    )
    evaluation.save(update_fields=["comment", "status", "updated_at"])
    for criterion_id, score in parsed.items():
        EvaluationScore.objects.update_or_create(
            evaluation=evaluation, criteria_id=criterion_id, defaults={"score": score},
        )
    if submitted and not was_submitted:
        audit_record(juror, "evaluation.submit", evaluation)
    return evaluation


def template_has_scores(template):
    return EvaluationScore.objects.filter(criteria__evaluationtemplate=template).exists()


def criterion_total(evaluation):
    rows = list(evaluation.scores.select_related("criteria"))
    if not rows:
        return Decimal("0.00")
    weighted = Decimal("0")
    weights = Decimal("0")
    for row in rows:
        weight = Decimal(str(row.criteria.weightage))
        weighted += Decimal(row.score) / Decimal(row.criteria.max_score) * weight
        weights += weight
    if weights <= 0:
        return Decimal("0.00")
    return (Decimal(100) * weighted / weights).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def round_rankings(round_obj):
    panels = list(JuryPanelConfiguration.objects.filter(round=round_obj).prefetch_related("juries"))
    expected_jurors = sum(panel.juries.count() for panel in panels)
    registrations = Registration.objects.filter(round=round_obj).select_related("team", "registrar")
    rows = []
    for registration in registrations:
        submitted = list(Evaluation.objects.filter(
            registration=registration, panel__round=round_obj, status=Evaluation.Status.SUBMITTED,
        ).prefetch_related("scores__criteria"))
        totals = [criterion_total(evaluation) for evaluation in submitted]
        mean = (sum(totals, Decimal("0")) / len(totals)).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP,
        ) if totals else None
        rows.append({
            "registration": registration,
            "score": mean,
            "submitted_jurors": len(submitted),
            "expected_jurors": expected_jurors,
            "incomplete": len(submitted) < expected_jurors,
            "rank": None,
        })
    rows.sort(key=lambda row: (row["score"] is not None, row["score"] or Decimal("-1")), reverse=True)
    previous_score = object()
    previous_rank = None
    for index, row in enumerate(rows, start=1):
        if row["score"] is None:
            continue
        if row["score"] != previous_score:
            previous_rank = index
            previous_score = row["score"]
        row["rank"] = previous_rank
    return rows
