from django.shortcuts import render
from django.contrib.auth.decorators import login_required
from provision.models import Event

@login_required(login_url='signup')
def dashboard(request):
    return render(request, 'participate/dashboard.html')

def event_detail(request, uuid, event_name):
    event = Event.objects.get(uuid=uuid)
    return render(request, 'participate/event_detail.html', {"event": event})