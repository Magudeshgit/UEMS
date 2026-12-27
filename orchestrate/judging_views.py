from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied, ValidationError
from django.shortcuts import get_object_or_404, render
from django.views.decorators.http import require_http_methods

from orchestrate.models import Evaluation
from orchestrate.services.evaluations import judging_window_open, save_evaluation
from participate.models import Registration, RoundFileSubmission
from provision.models import JuryPanelConfiguration


@login_required
def judging_dashboard(request):
    panels = JuryPanelConfiguration.objects.filter(juries=request.user).select_related(
        "round__track__event", "evaluation_template",
    ).prefetch_related("juries").order_by("judging_window_start")
    panel_rows = []
    for panel in panels:
        registrations = Registration.objects.filter(round=panel.round)
        panel_rows.append({
            "panel": panel,
            "registrations": registrations,
            "submitted_count": Evaluation.objects.filter(
                panel=panel, juror=request.user, status=Evaluation.Status.SUBMITTED,
            ).count(),
            "registration_count": registrations.count(),
            "open": judging_window_open(panel),
        })
    return render(request, "orchestrate/judging_dashboard.html", {"panel_rows": panel_rows})


@login_required
@require_http_methods(["GET", "POST"])
def judge_registration(request, panel_id, registration_id):
    panel = get_object_or_404(
        JuryPanelConfiguration.objects.select_related("round__track__event", "evaluation_template"),
        pk=panel_id, juries=request.user,
    )
    if not judging_window_open(panel):
        raise PermissionDenied("The judging window is closed.")
    registration = get_object_or_404(
        Registration.objects.select_related("round", "team", "registrar"),
        pk=registration_id, round=panel.round,
    )
    if panel.evaluation_template_id is None:
        raise PermissionDenied("This panel has no evaluation template.")
    criteria = panel.evaluation_template.criteria.order_by("pk")
    evaluation = Evaluation.objects.filter(panel=panel, juror=request.user, registration=registration).first()
    if request.method == "POST":
        scores = {}
        for criterion in criteria:
            raw_score = request.POST.get(f"score_{criterion.pk}")
            if raw_score not in (None, ""):
                scores[criterion.pk] = raw_score
        submitted = request.POST.get("action") == "submit"
        if request.POST.get("action") not in {"draft", "submit"}:
            return render(request, "orchestrate/judge_registration.html", {
                "panel": panel, "registration": registration, "criteria": criteria,
                "evaluation": evaluation, "error": "Choose Save draft or Submit evaluation.",
            }, status=400)
        try:
            evaluation = save_evaluation(
                request.user, panel, registration, scores,
                submitted=submitted, comment=request.POST.get("comment", ""),
            )
        except (PermissionDenied, ValidationError) as exc:
            return render(request, "orchestrate/judge_registration.html", {
                "panel": panel, "registration": registration, "criteria": criteria,
                "evaluation": evaluation, "error": str(exc),
            }, status=400)
    score_map = {row.criteria_id: row.score for row in evaluation.scores.all()} if evaluation else {}
    score_fields = [(criterion, score_map.get(criterion.pk, "")) for criterion in criteria]
    submissions = RoundFileSubmission.objects.filter(
        registration=registration, file_submission_requirement__file_submission_manager__round=panel.round,
    ).select_related("file", "file_submission_requirement")
    progress = {
        "submitted": Evaluation.objects.filter(
            panel=panel, registration=registration, status=Evaluation.Status.SUBMITTED,
        ).count(),
        "expected": panel.juries.count(),
    }
    return render(request, "orchestrate/judge_registration.html", {
        "panel": panel, "registration": registration, "criteria": criteria,
        "score_map": score_map, "score_fields": score_fields, "evaluation": evaluation, "submissions": submissions,
        "progress": progress,
    })
