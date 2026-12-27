from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.http import HttpResponseForbidden
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from identity.policy import can
from participate.services.attendance import check_in, check_out, search_members
from participate.models import AttendanceLog
from orchestrate.services.configuration import delete_configuration
from provision.forms import AttendanceConfigurationForm
from provision.models import AttendanceConfiguration, Event, EventRound


def _event_round(uuid, event_name, round_id):
    event = get_object_or_404(Event, uuid=uuid, event_name=event_name)
    round_obj = get_object_or_404(EventRound.objects.select_related("track__event"), pk=round_id, track__event=event)
    return event, round_obj


@login_required
def attendance_configuration(request, uuid, event_name):
    event = get_object_or_404(Event, uuid=uuid, event_name=event_name)
    all_configs = AttendanceConfiguration.objects.filter(round__track__event=event).select_related("round", "round__track")
    configs = []
    configured_round_ids = set()
    for config in all_configs:
        configured_round_ids.add(config.round_id)
        if can(request.user, "read_attendance_configuration", event, config):
            config.can_update = can(request.user, "update_attendance_configuration", event, config)
            config.can_delete = can(request.user, "delete_attendance_configuration", event, config)
            configs.append(config)
    available_rounds = [
        round_obj
        for round_obj in EventRound.objects.filter(track__event=event).select_related("track")
        if round_obj.pk not in configured_round_ids
        and can(request.user, "create_attendance_configuration", event, round_obj)
    ]
    return render(request, "orchestrate/attendance_configurations.html", {
        "event": event, "configs": configs, "available_rounds": available_rounds,
    })


@login_required
def attendance_configure(request, uuid, event_name, round_id):
    event, round_obj = _event_round(uuid, event_name, round_id)
    existing = AttendanceConfiguration.objects.filter(round=round_obj).first()
    code = "update_attendance_configuration" if existing else "create_attendance_configuration"
    if not can(request.user, code, event, existing or round_obj):
        return HttpResponseForbidden("You do not have permission to configure attendance for this round.")
    if existing and existing.attendance_logs.exists():
        return HttpResponse("Attendance configuration is read-only after marking begins.", status=409)
    form = AttendanceConfigurationForm(request.POST or None, instance=existing, round=round_obj)
    if request.method == "POST" and form.is_valid():
        config = form.save(commit=False)
        config.round = round_obj
        config.creator = config.creator or request.user
        config.save()
        return redirect("attendance_configuration", uuid=event.uuid, event_name=event.event_name)
    return render(request, "orchestrate/attendance_configure.html", {"event": event, "round": round_obj, "form": form}, status=400 if request.method == "POST" else 200)


@login_required
@require_POST
def attendance_delete(request, uuid, event_name, round_id):
    event, round_obj = _event_round(uuid, event_name, round_id)
    config = get_object_or_404(AttendanceConfiguration, round=round_obj)
    if not can(request.user, "delete_attendance_configuration", event, config):
        return HttpResponseForbidden("You do not have permission to delete attendance configuration for this round.")
    if config.attendance_logs.exists():
        return HttpResponse("Attendance configuration cannot be deleted after attendance is marked.", status=409)
    delete_configuration(request.user, config, action="attendance_config.delete")
    return redirect("attendance_configuration", uuid=event.uuid, event_name=event.event_name)


@login_required
def attendance_marking(request, uuid, event_name, round_id):
    event, round_obj = _event_round(uuid, event_name, round_id)
    config = get_object_or_404(AttendanceConfiguration, round=round_obj)
    if not can(request.user, "read_attendance_configuration", event, config):
        return HttpResponseForbidden("You do not have permission to view attendance for this round.")
    query = request.GET.get("q", "")
    members = search_members(config, query)
    attendance = {row.user_id: row for row in AttendanceLog.objects.filter(attendance_configuration=config)}
    for member in members:
        member.attendance = attendance.get(member.user_id)
        profile = getattr(member.user, "studentprofile", None) or getattr(member.user, "externalstudentprofile", None)
        member.register_number = getattr(profile, "register_number", "")
    can_mark = can(request.user, "update_attendance_configuration", event, config)
    return render(request, "orchestrate/attendance_marking.html", {
        "event": event, "round": round_obj, "config": config,
        "members": members, "query": query, "can_mark": can_mark,
    })


@login_required
@require_POST
def attendance_mark(request, uuid, event_name, round_id):
    event, round_obj = _event_round(uuid, event_name, round_id)
    config = get_object_or_404(AttendanceConfiguration, round=round_obj)
    if not can(request.user, "update_attendance_configuration", event, config):
        return HttpResponseForbidden("You do not have permission to mark attendance for this round.")
    action = "check_out" if request.POST.get("check_out_user_id") else request.POST.get("action")
    user_ids = request.POST.getlist("user_ids") if action == "bulk_check_in" else [request.POST.get("check_out_user_id") or request.POST.get("user_id", "")]
    errors = []
    for user_id in user_ids:
        try:
            if action in {"bulk_check_in", "check_in"}:
                check_in(config.pk, round_obj.pk, int(user_id))
            elif action == "check_out":
                check_out(config.pk, round_obj.pk, int(user_id))
            else:
                raise ValidationError("Unknown attendance action.")
        except (ValidationError, TypeError, ValueError) as exc:
            errors.extend(getattr(exc, "messages", [str(exc)]))
    if errors:
        from django.contrib import messages
        messages.error(request, "; ".join(errors))
    return redirect("attendance_marking", uuid=event.uuid, event_name=event.event_name, round_id=round_obj.pk)
