from django import forms
from django.core.exceptions import ValidationError

from .models import (
    AttendanceConfiguration, EvaluationTemplate, Event, EventRound, EventTrack,
    FileSubmissionConfiguration, JuryPanelConfiguration,
    RegistrationConfiguration, TeamConfiguration,
)


class EventTrackForm(forms.ModelForm):
    class Meta:
        model = EventTrack
        fields = ["track_name", "track_description"]

    def clean_track_name(self):
        name = (self.cleaned_data.get("track_name") or "").strip()
        if not name:
            raise ValidationError("Track name is required.")
        return name


class EventForm(forms.ModelForm):
    class Meta:
        model = Event
        fields = ["event_name", "event_short_description", "event_long_description", "event_tags", "event_start", "event_end", "event_venue", "event_generic", "organizer_name", "macro_event"]
        widgets = {"event_start": forms.DateTimeInput(attrs={"type": "datetime-local"}), "event_end": forms.DateTimeInput(attrs={"type": "datetime-local"})}

    def __init__(self, *args, creator=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["macro_event"].required = False
        if creator is not None:
            qs = Event.objects.filter(creator=creator)
            if self.instance and self.instance.pk:
                qs = qs.exclude(pk=self.instance.pk)
            self.fields["macro_event"].queryset = qs
        elif self.instance and self.instance.pk:
            self.fields["macro_event"].queryset = Event.objects.exclude(pk=self.instance.pk)

    def clean(self):
        data = super().clean()
        start, end = data.get("event_start"), data.get("event_end")
        if start and end and start >= end:
            self.add_error("event_end", "Event end must be after its start.")
        macro = data.get("macro_event")
        if macro and self.instance and self.instance.pk and macro.pk == self.instance.pk:
            self.add_error("macro_event", "An event cannot be its own parent.")
        if start and end and self.instance and self.instance.pk:
            out_of_range = EventRound.objects.filter(track__event=self.instance).filter(
                round_start__lt=start
            ) | EventRound.objects.filter(track__event=self.instance).filter(
                round_end__gt=end
            )
            if out_of_range.exists():
                self.add_error(None, "Existing rounds must remain inside the event window.")
        return data


class EventRoundForm(forms.ModelForm):
    class Meta:
        model = EventRound
        fields = ["round_name", "round_description", "round_generic", "round_mode", "round_start", "round_end", "round_venue", "compulsory_participation"]
        widgets = {"round_start": forms.DateTimeInput(attrs={"type": "datetime-local"}), "round_end": forms.DateTimeInput(attrs={"type": "datetime-local"})}

    def __init__(self, *args, event=None, track=None, **kwargs):
        self.event = event
        self.track = track or getattr(kwargs.get("instance"), "track", None)
        super().__init__(*args, **kwargs)

    def clean(self):
        data = super().clean()
        start, end = data.get("round_start"), data.get("round_end")
        if start and end and start >= end:
            self.add_error("round_end", "Round end must be after its start.")
        previous_id_raw = self.data.get("previous_round_id") if self.is_bound else None
        previous_id_str = str(previous_id_raw).strip() if previous_id_raw is not None else ""
        data["previous_round_obj"] = None
        if previous_id_str and previous_id_str != "0":
            try:
                previous_id = int(previous_id_str)
            except (ValueError, TypeError):
                self.add_error(None, "Invalid previous round selection.")
            else:
                if self.instance and self.instance.pk and previous_id == self.instance.pk:
                    self.add_error(None, "A round cannot reference itself as previous round.")
                else:
                    previous = EventRound.objects.filter(pk=previous_id, track=self.track).first() if self.track else None
                    if previous is None:
                        self.add_error(None, "Previous round must belong to this track.")
                    elif start and start < previous.round_end:
                        self.add_error("round_start", "Round must start after the previous round ends.")
                    else:
                        data["previous_round_obj"] = previous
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
    def __init__(self, *args, round=None, **kwargs):
        self.round = round or getattr(kwargs.get("instance"), "round", None)
        super().__init__(*args, **kwargs)
        if self.round is not None:
            self.fields["evaluation_template"].queryset = EvaluationTemplate.objects.filter(
                event=self.round.track.event
            )
        else:
            self.fields["evaluation_template"].queryset = EvaluationTemplate.objects.none()

    class Meta:
        model = JuryPanelConfiguration
        fields = ["jury_panel_name", "jury_panel_description", "judging_window_start", "judging_window_end", "manual_override", "evaluation_template"]

    def clean(self):
        data = super().clean()
        start, end = data.get("judging_window_start"), data.get("judging_window_end")
        if start and end and start >= end:
            self.add_error("judging_window_end", "Judging must end after it starts.")
        if self.round:
            if start and not self.round.round_start <= start <= self.round.round_end:
                self.add_error("judging_window_start", "Judging must be inside the round window.")
            if end and not self.round.round_start <= end <= self.round.round_end:
                self.add_error("judging_window_end", "Judging must be inside the round window.")
        return data


class AttendanceConfigurationForm(forms.ModelForm):
    def __init__(self, *args, round=None, **kwargs):
        self.round = round or getattr(kwargs.get("instance"), "round", None)
        super().__init__(*args, **kwargs)

    class Meta:
        model = AttendanceConfiguration
        fields = ["configuration_name", "attendance_window_start", "attendance_window_close", "manual_override"]

    def clean(self):
        data = super().clean()
        start, close = data.get("attendance_window_start"), data.get("attendance_window_close")
        if start and close and start.date() > close:
            self.add_error("attendance_window_close", "Attendance must close after it opens.")
        if self.round:
            if start and not self.round.round_start <= start <= self.round.round_end:
                self.add_error("attendance_window_start", "Attendance must be inside the round window.")
            if close and not self.round.round_start.date() <= close <= self.round.round_end.date():
                self.add_error("attendance_window_close", "Attendance must be inside the round window.")
        return data


class FileSubmissionConfigurationForm(forms.ModelForm):
    def __init__(self, *args, round=None, **kwargs):
        instance = kwargs.get("instance")
        self.round = round or (instance.file_submission_manager.round if instance and instance.file_submission_manager_id else None)
        super().__init__(*args, **kwargs)

    class Meta:
        model = FileSubmissionConfiguration
        fields = ["file_name", "file_description", "file_mime", "max_file_size", "upload_window_start", "upload_window_end", "file_template"]

    def clean(self):
        data = super().clean()
        if data.get("max_file_size") is not None and data["max_file_size"] <= 0:
            self.add_error("max_file_size", "File size must be positive.")
        start, end = data.get("upload_window_start"), data.get("upload_window_end")
        if start and end and start >= end:
            self.add_error("upload_window_end", "Upload window must end after it starts.")
        if self.round:
            if start and not self.round.round_start <= start <= self.round.round_end:
                self.add_error("upload_window_start", "Upload window must be inside the round window.")
            if end and not self.round.round_start <= end <= self.round.round_end:
                self.add_error("upload_window_end", "Upload window must be inside the round window.")
        return data
