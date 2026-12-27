from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.http import HttpResponse, HttpResponseForbidden
from django.shortcuts import get_object_or_404, render

from identity.models import Department
from identity.policy import can
from provision.models import Event, EventRound, EventTrack
from .services.reports import REPORTS, csv_content, report_rows


@login_required
def event_report(request, uuid, event_name, report_type):
    event = get_object_or_404(Event, uuid=uuid, event_name=event_name)
    if report_type not in REPORTS:
        return HttpResponse("Unknown report.", status=404)
    read_code, download_code, title = REPORTS[report_type]
    readable_rounds = [
        round_obj for round_obj in EventRound.objects.filter(track__event=event).select_related("track")
        if can(request.user, read_code, event, round_obj)
    ]
    exporting = request.GET.get("format") == "csv"
    if exporting:
        code = download_code
        allowed_rounds = [
            round_obj for round_obj in readable_rounds if can(request.user, code, event, round_obj)
        ]
    else:
        allowed_rounds = readable_rounds
    if not allowed_rounds:
        return HttpResponseForbidden("You do not have permission to view this report.")

    track_value = request.GET.get("track", "")
    if track_value:
        track = get_object_or_404(EventTrack, pk=track_value, event=event)
        allowed_rounds = [item for item in allowed_rounds if item.track_id == track.pk]
    round_value = request.GET.get("round", "")
    if round_value:
        selected_round = get_object_or_404(EventRound, pk=round_value, track__event=event)
        if selected_round.pk not in {item.pk for item in allowed_rounds}:
            return HttpResponseForbidden("You do not have permission to view this round’s report.")
        allowed_rounds = [selected_round]
    department_value = request.GET.get("department", "")
    if department_value and not Department.objects.filter(pk=department_value).exists():
        return HttpResponse("Unknown department.", status=400)
    rows = report_rows(report_type, [item.pk for item in allowed_rounds], department_id=department_value or None)
    if exporting:
        response = HttpResponse(csv_content(report_type, rows), content_type="text/csv; charset=utf-8")
        response["Content-Disposition"] = f'attachment; filename="{report_type}-report.csv"'
        return response
    page = Paginator(rows, 50).get_page(request.GET.get("page"))
    headers = list(rows[0].keys()) if rows else []
    export_query = request.GET.copy()
    export_query["format"] = "csv"
    export_query.pop("page", None)
    tracks = EventTrack.objects.filter(event=event).order_by("track_name")
    departments = Department.objects.order_by("name")
    return render(request, "orchestrate/event_report.html", {
        "event": event, "report_type": report_type, "title": title,
        "rows": page.object_list, "page_obj": page, "tracks": tracks,
        "headers": headers, "csv_url": f"{request.path}?{export_query.urlencode()}",
        "rounds": allowed_rounds, "departments": departments,
        "selected_track": track_value, "selected_round": round_value,
        "selected_department": department_value,
        "can_download": all(can(request.user, download_code, event, item) for item in allowed_rounds),
    })

