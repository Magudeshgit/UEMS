from django.conf import settings
from django.http import Http404
from django.shortcuts import render
from django.views.decorators.http import require_GET
from django import forms


class StyleguideForm(forms.Form):
    event_name = forms.CharField(label="Event name", help_text="Use a concise, recognizable name.")


@require_GET
def styleguide(request):
    if not settings.DEBUG:
        raise Http404
    sample_form = StyleguideForm(data={"event_name": ""})
    sample_form.is_valid()
    return render(request, "theme/styleguide.html", {
        "sample_form": sample_form,
        "sample_steps": [
            {"label": "Details", "complete": True},
            {"label": "Review", "current": True},
            {"label": "Submit"},
        ],
        "sample_headers": ["Member", "Status"],
        "sample_rows": [["Alex Morgan", "Confirmed"], ["Sam Lee", "Pending"]],
    })
