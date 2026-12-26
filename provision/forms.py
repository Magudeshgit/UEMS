from django import forms
from django.core.exceptions import ValidationError

from .models import (
    AttendanceConfiguration, Event, EventRound, FileSubmissionConfiguration,
    JuryPanelConfiguration, RegistrationConfiguration, TeamConfiguration,
)


class EventForm(forms.ModelForm):
    class Meta:
        model = Event
        fields = ["event_name", "event_short_description", "event_long_description", "event_tags", "event_start", "event_end", "event_venue", "event_generic", "organizer_name", "macro_event"]
        widgets = {"event_start": forms.DateTimeInput(attrs={"type": "datetime-local"}), "event_end": forms.DateTimeInput(attrs={"type": "datetime-local"})}

    def clean(self):
        data = super().clean()
        start, end = data.get("event_start"), data.get("event_end")
        if start and end and start >= end:
            self.add_error("event_end", "Event end must be after its start.")
        return data


class EventRoundForm(forms.ModelForm):
    class Meta:
        model = EventRound
        fields = ["round_name", "round_description", "round_generic", "round_mode", "round_start", "round_end", "round_venue", "compulsory_participation"]
        widgets = {"round_start": forms.DateTimeInput(attrs={"type": "datetime-local"}), "round_end": forms.DateTimeInput(attrs={"type": "datetime-local"})}

    def __init__(self, *args, event=None, **kwargs):
        self.event = event
        super().__init__(*args, **kwargs)

    def clean(self):
        data = super().clean()
        start, end = data.get("round_start"), data.get("round_end")
        if start and end and start >= end:
            self.add_error("round_end", "Round end must be after its start.")
        if self.event:
            if start and (start < self.event.event_start or start > self.event.event_end):
                self.add_error("round_start", "Round must start during the event.")
            if end and (end < self.event.event_start or end > self.event.event_end):
                self.add_error("round_end", "Round must end during the event.")
        return data


class TeamConfigurationForm(forms.ModelForm):
    class Meta:
        model = TeamConfiguration
        fields = ["team_configuration_name", "min_team_size", "max_team_size"]

    def clean(self):
        data = super().clean()
        low, high = data.get("min_team_size"), data.get("max_team_size")
        if low is not None and low < 1:
            self.add_error("min_team_size", "Minimum size must be positive.")
        if low is not None and high is not None and low > high:
            self.add_error("max_team_size", "Maximum size must be at least the minimum.")
        return data


class RegistrationConfigurationForm(forms.ModelForm):
    class Meta:
        model = RegistrationConfiguration
        fields = ["registration_start", "registration_end", "max_participants", "team_configuration", "allow_internal_registration", "allow_external_registration", "allow_faculty_registration"]
        widgets = {"registration_start": forms.DateTimeInput(attrs={"type": "datetime-local"}), "registration_end": forms.DateTimeInput(attrs={"type": "datetime-local"})}

    def __init__(self, *args, round=None, **kwargs):
        self.round = round
        super().__init__(*args, **kwargs)
        if round is not None:
            self.fields["team_configuration"].queryset = TeamConfiguration.objects.filter(event=round.track.event)

    def clean(self):
        data = super().clean()
        start, end, capacity = data.get("registration_start"), data.get("registration_end"), data.get("max_participants")
        if start and end and start >= end:
            self.add_error("registration_end", "Registration must end after it starts.")
        if capacity is not None and capacity < 1:
            self.add_error("max_participants", "Capacity must be positive.")
        if self.round:
            if start and (start < self.round.round_start or start > self.round.round_end):
                self.add_error("registration_start", "Registration must be inside the round window.")
            if end and (end < self.round.round_start or end > self.round.round_end):
                self.add_error("registration_end", "Registration must be inside the round window.")
        return data


class JuryPanelConfigurationForm(forms.ModelForm):
    class Meta:
        model = JuryPanelConfiguration
        fields = ["jury_panel_name", "jury_panel_description", "judging_window_start", "judging_window_end", "manual_override", "evaluation_template"]

    def clean(self):
        data = super().clean()
        if data.get("judging_window_start") and data.get("judging_window_end") and data["judging_window_start"] >= data["judging_window_end"]:
            self.add_error("judging_window_end", "Judging must end after it starts.")
        return data


class AttendanceConfigurationForm(forms.ModelForm):
    class Meta:
        model = AttendanceConfiguration
        fields = ["configuration_name", "attendance_window_start", "attendance_window_close", "manual_override"]


class FileSubmissionConfigurationForm(forms.ModelForm):
    class Meta:
        model = FileSubmissionConfiguration
        fields = ["file_name", "file_description", "file_mime", "max_file_size", "upload_window_start", "upload_window_end", "file_template"]

    def clean(self):
        data = super().clean()
        if data.get("max_file_size") is not None and data["max_file_size"] <= 0:
            self.add_error("max_file_size", "File size must be positive.")
        if data.get("upload_window_start") and data.get("upload_window_end") and data["upload_window_start"] >= data["upload_window_end"]:
            self.add_error("upload_window_end", "Upload window must end after it starts.")
        return data
