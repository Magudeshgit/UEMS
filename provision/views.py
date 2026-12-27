from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
import json
from django.http import HttpResponseRedirect, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_GET, require_POST, require_http_methods

from participate.models import Registration, RegistrationMember
from provision.models import File, FileSubmissionConfiguration, SupportFile, SupportFileEventConfiguration
from provision.models import FileSubmissionManager, JuryPanelConfiguration, EventRound
from identity.policy import can as policy_can
from provision.services.uploads import DOWNLOAD_URL_TTL
from participate.models import SupportFileAcknowledgement
from provision.fileHelper import get_presignedurl


@require_GET
def download_file(request, file_id):
    file_obj = get_object_or_404(File, pk=file_id, presence_verified=True)
    if file_obj.public_viewable:
        return HttpResponseRedirect(file_obj.get_public_url())
    if not request.user.is_authenticated:
        raise PermissionDenied
    if file_obj.creator_id == request.user.pk or SupportFile.objects.filter(file=file_obj, user=request.user).exists():
        return HttpResponseRedirect(get_presignedurl(file_obj.generated_name, "get_object", expires=DOWNLOAD_URL_TTL))

    # Submission and support-file access is granted only through a registration
    # that belongs to this user and a round they participate in.
    if RegistrationMember.objects.filter(user=request.user, registration__file_submissions__file=file_obj).exists():
        return HttpResponseRedirect(get_presignedurl(file_obj.generated_name, "get_object", expires=DOWNLOAD_URL_TTL))
    if SupportFileEventConfiguration.objects.filter(
        file__file=file_obj,
        round__registrations__members__user=request.user,
    ).exists():
        return HttpResponseRedirect(get_presignedurl(file_obj.generated_name, "get_object", expires=DOWNLOAD_URL_TTL))
    submission = file_obj.file_submissions.select_related(
        "file_submission_requirement__file_submission_manager__round__track__event",
    ).first()
    if submission:
        round_obj = submission.file_submission_requirement.file_submission_manager.round
        event = round_obj.track.event
        organizer = policy_can(
            request.user, "read_file_submission", event, round_obj,
        )
        juror = JuryPanelConfiguration.objects.filter(round=round_obj, juries=request.user).exists()
        if organizer or juror:
            return HttpResponseRedirect(get_presignedurl(file_obj.generated_name, "get_object", expires=DOWNLOAD_URL_TTL))
    raise PermissionDenied


@login_required
@require_GET
def round_submissions(request, round_id):
    from participate.models import Registration, RoundFileSubmission
    managers = FileSubmissionManager.objects.filter(round_id=round_id).select_related("round__track__event")
    first_manager = managers.first()
    if first_manager is None:
        raise PermissionDenied
    event = first_manager.round.track.event
    organizer = policy_can(request.user, "read_file_submission", event, first_manager.round)
    juror = JuryPanelConfiguration.objects.filter(round_id=round_id, juries=request.user).exists()
    if not (organizer or juror):
        raise PermissionDenied
    rows = RoundFileSubmission.objects.filter(
        file_submission_requirement__file_submission_manager__round_id=round_id,
    ).select_related("file", "registration__team", "registration__registrar", "file_submission_requirement")
    submitted = {(row.registration_id, row.file_submission_requirement_id): row for row in rows}
    output = []
    for registration in Registration.objects.filter(round_id=round_id).select_related("team", "registrar"):
        for requirement in FileSubmissionConfiguration.objects.filter(file_submission_manager__round_id=round_id):
            row = submitted.get((registration.pk, requirement.pk))
            output.append({
                "registration_id": registration.pk,
                "participant": registration.team.team_name if registration.team_id else registration.registrar.get_full_name(),
                "requirement_id": requirement.pk,
                "requirement": requirement.file_name,
                "submitted": row is not None,
                "file_id": row.file_id if row else None,
                "download_url": f"/provision/file/{row.file_id}/download/" if row else None,
            })
    return JsonResponse({"submissions": output})


@login_required
@require_GET
def round_submissions_page(request, round_id):
    from participate.models import RoundFileSubmission
    round_obj = get_object_or_404(EventRound.objects.select_related("track__event"), pk=round_id)
    if not (policy_can(request.user, "read_file_submission", round_obj.track.event, round_obj)
            or JuryPanelConfiguration.objects.filter(round=round_obj, juries=request.user).exists()):
        raise PermissionDenied
    requirements = list(FileSubmissionConfiguration.objects.filter(
        file_submission_manager__round=round_obj,
    ).order_by("pk"))
    rows = RoundFileSubmission.objects.filter(
        file_submission_requirement__in=requirements,
    ).select_related("file", "registration__team", "registration__registrar")
    submitted = {(row.registration_id, row.file_submission_requirement_id): row for row in rows}
    participants = []
    for registration in Registration.objects.filter(round=round_obj).select_related("team", "registrar"):
        participant = registration.team.team_name if registration.team_id else registration.registrar.get_full_name()
        participants.append({
            "name": participant,
            "items": [{"requirement": requirement, "submission": submitted.get((registration.pk, requirement.pk))}
                      for requirement in requirements],
        })
    return render(request, "provision/round_submissions.html", {
        "event": round_obj.track.event, "round": round_obj, "participants": participants,
    })


@login_required
@require_http_methods(["GET", "POST"])
def support_library(request):
    if request.method == "GET":
        rows = SupportFile.objects.filter(user=request.user).select_related("file").order_by("-pk")
        return render(request, "provision/support_library.html", {"support_files": rows})
    try:
        data = json.loads(request.body or "{}")
        if isinstance(data, dict) and isinstance(data.get("file_details"), dict):
            from provision.fileHelper import create_files
            created = create_files(data["file_details"], request.user)
            support_files = []
            for purpose, file_obj in created.items():
                support_file, _ = SupportFile.objects.get_or_create(
                    file=file_obj, user=request.user,
                    defaults={"purpose": purpose},
                )
                support_files.append(support_file.pk)
            return JsonResponse({"ids": support_files}, status=201)
        if not isinstance(data, dict):
            raise ValueError
        file_obj = File.objects.get(pk=data.get("file_id"), creator=request.user, presence_verified=True)
    except (ValueError, TypeError, File.DoesNotExist, json.JSONDecodeError):
        return JsonResponse({"error": "A verified file uploaded by you is required."}, status=400)
    support_file, created = SupportFile.objects.get_or_create(
        file=file_obj, user=request.user,
        defaults={"purpose": str(data.get("purpose", "")).strip()},
    )
    if not created:
        support_file.purpose = str(data.get("purpose", "")).strip()
        support_file.save(update_fields=["purpose"])
    return JsonResponse({"id": support_file.pk}, status=201 if created else 200)


@login_required
@require_http_methods(["PATCH", "DELETE"])
def support_library_item(request, support_file_id):
    support_file = get_object_or_404(SupportFile, pk=support_file_id, user=request.user)
    if request.method == "DELETE":
        if SupportFileEventConfiguration.objects.filter(file=support_file).exists():
            return JsonResponse({"error": "A support file attached to a round cannot be deleted."}, status=409)
        support_file.delete()
        return JsonResponse({"status": "deleted"})
    try:
        data = json.loads(request.body or "{}")
    except (TypeError, json.JSONDecodeError):
        return JsonResponse({"error": "Request body must be valid JSON."}, status=400)
    name = data.get("name")
    purpose = data.get("purpose")
    if name is not None:
        if not isinstance(name, str) or not name.strip():
            return JsonResponse({"error": "Name is required."}, status=400)
        support_file.file.original_name = name.strip()[:255]
        support_file.file.save(update_fields=["original_name"])
    if purpose is not None:
        support_file.purpose = str(purpose).strip()
        support_file.save(update_fields=["purpose"])
    return JsonResponse({"status": "updated"})


@login_required
@require_http_methods(["GET", "POST"])
def attach_support_file(request, round_id):
    round_obj = get_object_or_404(EventRound.objects.select_related("track__event"), pk=round_id)
    if not policy_can(request.user, "create_support_file_config", round_obj.track.event, round_obj):
        raise PermissionDenied
    if request.method == "GET":
        support_files = SupportFile.objects.filter(user=request.user, file__presence_verified=True).select_related("file")
        requirements = SupportFileEventConfiguration.objects.filter(round=round_obj).select_related("file__file")
        return render(request, "provision/attach_support_files.html", {
            "event": round_obj.track.event, "round": round_obj,
            "support_files": support_files, "requirements": requirements,
        })
    try:
        if request.content_type == "application/json":
            data = json.loads(request.body)
            if not isinstance(data, dict):
                raise ValueError
            support_file_id = data.get("support_file_id")
            restricted = bool(data.get("restrict_registration_until_download"))
        else:
            support_file_id = request.POST.get("support_file_id")
            restricted = request.POST.get("restrict_registration_until_download") == "on"
        support_file = SupportFile.objects.get(pk=support_file_id, user=request.user)
    except (ValueError, TypeError, SupportFile.DoesNotExist, json.JSONDecodeError):
        return JsonResponse({"error": "Your support file was not found."}, status=400)
    config, _ = SupportFileEventConfiguration.objects.update_or_create(
        round=round_obj, file=support_file,
        defaults={"restrict_registration_until_download": restricted},
    )
    if request.content_type != "application/json":
        return redirect("attach_support_file", round_id=round_obj.pk)
    return JsonResponse({"id": config.pk}, status=201)


@login_required
@require_POST
def acknowledge_support_file(request, requirement_id):
    requirement = get_object_or_404(SupportFileEventConfiguration.objects.select_related("round"), pk=requirement_id)
    from participate.models import RegistrationMember
    membership = RegistrationMember.objects.filter(round=requirement.round, user=request.user).select_related(
        "registration__team",
    ).first()
    if membership and membership.registration.team_id and membership.registration.team.team_lead_id != request.user.pk:
        raise PermissionDenied
    SupportFileAcknowledgement.objects.update_or_create(
        support_file_requirement=requirement, user=request.user,
        defaults={"registration": membership.registration if membership else None, "acknowledged": True},
    )
    if "text/html" in request.headers.get("Accept", ""):
        return redirect("event_detail", uuid=requirement.round.track.event.uuid,
                        event_name=requirement.round.track.event.event_name)
    return JsonResponse({"status": "acknowledged"})
