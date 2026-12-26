from django.shortcuts import render, get_object_or_404
from django.contrib.auth.decorators import login_required
from provision.models import Event

@login_required(login_url='signup')
def dashboard(request):
    return render(request, 'participate/dashboard.html')

def event_detail(request, uuid, event_name):
    event = get_object_or_404(Event, uuid=uuid, status="PUBLISHED")
    return render(request, 'participate/event_detail.html', {"event": event})