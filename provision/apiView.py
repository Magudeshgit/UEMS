import json
import math
from django.contrib.auth.decorators import login_required
from django.db.models import Value
from django.db.models.functions import StrIndex
from django.http import JsonResponse
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.http import require_POST

from identity.models import AccessControl, CustomUser
from provision.fileHelper import get_presignedurl
from provision.models import EvaluationCriteria, EvaluationTemplate, Event
from provision.upload_grants import issue_upload_key


MAX_UPLOAD_BYTES = 25 * 1024 * 1024
ALLOWED_UPLOAD_EXTENSIONS = {
    ".csv", ".doc", ".docx", ".gif", ".jpeg", ".jpg", ".pdf", ".png",
    ".ppt", ".pptx", ".txt", ".webp", ".xls", ".xlsx", ".zip",
}


@csrf_protect
@login_required
@require_POST
def presigned_url(request):
    try:
        files = json.loads(request.POST.get("filenameArray", ""))
    except (TypeError, json.JSONDecodeError):
        return JsonResponse({"error": "filenameArray must be valid JSON."}, status=400)
    if not isinstance(files, list) or not files:
        return JsonResponse({"error": "At least one file is required."}, status=400)
    if len(files) > 20:
        return JsonResponse({"error": "No more than 20 files can be presigned at once."}, status=400)

    response = {}
    for item in files:
        if isinstance(item, str):
            # Old callers can only obtain a zero-byte grant; the current client sends size.
            name, size, content_type = item, 0, "application/octet-stream"
        elif isinstance(item, dict):
            name = item.get("name")
            size = item.get("size")
            content_type = item.get("content_type") or "application/octet-stream"
        else:
            return JsonResponse({"error": "Each file must include a name and size."}, status=400)

        if not isinstance(name, str) or not name or name != name.strip():
            return JsonResponse({"error": "File name is invalid."}, status=400)
        extension = name.rsplit(".", 1)[-1].lower() if "." in name else ""
        extension = f".{extension}"
        if extension not in ALLOWED_UPLOAD_EXTENSIONS:
            return JsonResponse({"error": f"File extension is not allowed: {name}"}, status=400)
        if isinstance(size, bool) or not isinstance(size, int) or size < 0 or size > MAX_UPLOAD_BYTES:
            return JsonResponse({"error": "File size is invalid or exceeds 25 MB."}, status=400)
        if name in response:
            return JsonResponse({"error": "File names in a request must be unique."}, status=400)

        key = issue_upload_key(request.user.pk, size, content_type)
        url = get_presignedurl(
            key,
            "put_object",
            expires=300,
            content_type=content_type,
            content_length=size,
        )
        response[name] = {"key": key, "url": url}

    return JsonResponse(response)


@csrf_protect
@login_required
@require_POST
def user_autofill(request):
    if not request.user.groups.filter(name="organizer").exists():
        return JsonResponse({"error": "Organizer access required."}, status=403)
    try:
        data = json.loads(request.body)
    except (TypeError, json.JSONDecodeError):
        return JsonResponse({"error": "Request body must be valid JSON."}, status=400)
    query = data.get("query") if isinstance(data, dict) else None
    if not isinstance(query, str) or len(query.strip()) < 3:
        return JsonResponse({"error": "Query must contain at least three characters."}, status=400)
    query = query.strip()
    related_results = (
        CustomUser.objects.filter(email__icontains=query)
        .values("email", "first_name", "last_name", "id")
        .annotate(si=StrIndex("email", Value(query)))
        .filter(si__gt=0)
        .order_by("si")[:10]
    )
    return JsonResponse(list(related_results), safe=False)


@csrf_protect
@login_required
@require_POST
def create_evaluation_template_api(request):
    try:
        data = json.loads(request.body)
    except (TypeError, json.JSONDecodeError):
        return JsonResponse({"error": "Request body must be valid JSON."}, status=400)
    if not isinstance(data, dict):
        return JsonResponse({"error": "Request body must be a JSON object."}, status=400)

    event = Event.objects.filter(pk=data.get("event_id")).first()
    if event is None:
        return JsonResponse({"error": "Event not found."}, status=404)
    if event.active_state() == "Completed":
        return JsonResponse({"error": "Completed events are read-only."}, status=409)
    creator = event.creator_id == request.user.pk
    delegated = AccessControl.objects.filter(
        user=request.user,
        event=event,
        content_type__model="jurypanelconfiguration",
        code_name="create_jury_panel",
    ).exists()
    if not (creator or delegated):
        return JsonResponse({"error": "Permission denied."}, status=403)

    template_name = data.get("template_name")
    criteria_data = data.get("criteria_data", [])
    if not isinstance(template_name, str) or not template_name.strip():
        return JsonResponse({"error": "Template name is required."}, status=400)
    if not isinstance(criteria_data, list):
        return JsonResponse({"error": "Criteria must be a list."}, status=400)

    criteria = []
    try:
        for item in criteria_data:
            if not isinstance(item, dict):
                raise ValueError
            title = item.get("title")
            max_score = int(item.get("max_score", 10))
            weightage = float(item.get("weightage", 1.0))
            if not isinstance(title, str) or not title.strip() or max_score < 1 or not math.isfinite(weightage) or weightage <= 0:
                raise ValueError
            criteria.append((title.strip(), max_score, weightage))
    except (TypeError, ValueError, OverflowError):
        return JsonResponse({"error": "Criteria values are invalid."}, status=400)

    template = EvaluationTemplate.objects.create(
        event=event,
        template_name=template_name.strip(),
        creator=request.user,
    )
    created_criteria = EvaluationCriteria.objects.bulk_create([
        EvaluationCriteria(
            criteria_title=title,
            max_score=max_score,
            weightage=weightage,
            creator=request.user,
        )
        for title, max_score, weightage in criteria
    ])
    if created_criteria:
        template.criteria.set(created_criteria)

    return JsonResponse({
        "status": "success",
        "id": template.id,
        "name": template.template_name,
        "criteria_count": template.criteria.count(),
    })
