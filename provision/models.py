from django.db import models
import os, uuid
from django.utils import timezone

class Event(models.Model):
    macro_event = models.ForeignKey("provision.Event", on_delete=models.CASCADE, null=True, blank=True)

    uuid = models.UUIDField(default=uuid.uuid4)
    event_name = models.CharField(max_length=255)

    event_short_description = models.TextField(blank=True)
    event_long_description = models.TextField(blank=True)
    event_tags = models.TextField(help_text="Comma Seperated Value", null=True, blank=True)

    event_start = models.DateTimeField()  
    event_end = models.DateTimeField()
    event_venue = models.CharField(max_length=255)

    event_generic_choice = [
        ('EXECUTION', 'Execution'),
        ('CONTAINER', 'Container')
    ]
    event_generic = models.CharField(max_length=50, choices=event_generic_choice)

    organizer_name = models.CharField(max_length=255)
   
    banner = models.ForeignKey("provision.File", null=True, blank=True, on_delete=models.SET_NULL, related_name="event_banner")
    poster = models.ForeignKey("provision.File", null=True, blank=True, on_delete=models.SET_NULL, related_name="event_poster")
    
    creator = models.ForeignKey("identity.CustomUser", on_delete=models.SET_NULL, null=True, related_name="created_events")
    created_at = models.DateTimeField(auto_now_add=True)



    def __str__(self):
        return self.event_name
    
    def active_state(self):
        now = timezone.now()
        if self.event_start < now < self.event_end: return "Ongoing"
        if self.event_start > now: return "Upcoming"
        if self.event_end < now : return "Completed"
    
    def formatted_date(self):
        start_str = self.event_start.strftime("%b %d, %Y")
        end_str = self.event_end.strftime("%b %d, %Y")
        if start_str == end_str:
            return start_str
        else:
            return f"{start_str} - {end_str}"
    
    def get_event_tags(self):
        if self.event_tags:
            return [tag.strip() for tag in self.event_tags.split(",")]
        return []
        

class EventTrack(models.Model):
    event = models.ForeignKey(Event, on_delete=models.CASCADE, related_name="tracks")
    track_name = models.CharField(max_length=255)
    track_description = models.TextField(blank=True, null=True)

    creator = models.ForeignKey("identity.CustomUser", on_delete=models.SET_NULL, null=True, related_name="created_tracks")
    created_at = models.DateTimeField(auto_now_add=True)

    default_track = models.BooleanField(default=False)

    def __str__(self):
        return f"{self.event.event_name}: {self.track_name}"
    
class EventRound(models.Model):
    track = models.ForeignKey(EventTrack, on_delete=models.CASCADE, related_name="rounds")
    
    round_name = models.CharField(max_length=255)
    round_description = models.TextField(blank=True, null=True)

    round_generic_types = [
        ('PROGRESSIVE', 'Progressive'),
        ('PUBLIC', 'Public')
    ]
    round_mode_types = [
        ('ONLINE', 'Online'),
        ('OFFLINE', 'Offline')
    ]
    round_generic = models.CharField(max_length=255, choices=round_generic_types)
    round_mode = models.CharField(max_length=255, choices=round_mode_types)
    previous_round = models.ForeignKey("self", on_delete=models.SET_NULL, null=True, blank=True)

    round_start = models.DateTimeField()  
    round_end = models.DateTimeField()
    round_venue = models.CharField(max_length=255)
    compulsory_participation = models.BooleanField(default=True)

    creator = models.ForeignKey("identity.CustomUser", on_delete=models.SET_NULL, null=True, related_name="created_event_round")
    created_at = models.DateTimeField(auto_now_add=True)

    poster = models.ForeignKey("provision.File", null=True, blank=True, on_delete=models.SET_NULL, related_name="event_round_poster")
    
    # If checked the record is non deletable
    default_round = models.BooleanField(default=False)
    # Attach Reg Config, Judge Config, file_sub/support_file req, attendance req, team config, 

    def __str__(self):
        return f"{self.track.event.event_name}: {self.round_name}" 


# Attachable Configurations Tables (Reg Config, Judge Config, file_sub/support_file req, attendance req, team config, etc.) can be created as needed with a ForeignKey to EventRound for extensibility and modularity.

class RegistrationConfiguration(models.Model):
    round = models.OneToOneField(EventRound,on_delete=models.CASCADE)

    registration_start = models.DateTimeField()
    registration_end = models.DateTimeField()
    max_participants = models.PositiveIntegerField(null=True, blank=True)
    team_configuration = models.ForeignKey("TeamConfiguration", on_delete=models.PROTECT, null=True, blank=True)

    only_cohort_registration = models.ManyToManyField("Cohort", blank=True, help_text="If selected, only users belonging to the selected cohorts can register. This overrides department and yos exemptions.")
    allow_internal_registration = models.BooleanField(default=True)
    allow_external_registration = models.BooleanField(default=False)
    allow_faculty_registration = models.BooleanField(default=False)


    creator = models.ForeignKey("identity.CustomUser", on_delete=models.SET_NULL, null=True, related_name="created_registration_configurations")
    created_at = models.DateTimeField(auto_now_add=True)

    def active_state(self):
        now = timezone.now()
        if self.registration_start < now < self.registration_end: return "Ongoing"
        if self.registration_start > now: return "Upcoming"
        if self.registration_end < now : return "Completed"

    def __str__(self):
        return f"{self.round.round_name} - Registration Configuration"

class RegistrationScopeMap(models.Model):
    scope_types = [
        ("MCET Student", "MCET Student"),
        ("External Student", "External Student"),
        ("Faculty", "Faculty"),
    ]

    registration_config = models.ForeignKey(RegistrationConfiguration, on_delete=models.CASCADE, related_name="registration_scopes")
    scope_type = models.CharField(max_length=255, choices=scope_types)
    
    department = models.ForeignKey("identity.Department", on_delete=models.CASCADE)
    year_of_study = models.ForeignKey("identity.YearOfStudy", on_delete=models.CASCADE, null=True, blank=True)

    def __str__(self):
        return f"{self.registration_config.round.round_name} - {self.scope_type} - {self.department.name} - YOS: {self.year_of_study.name if self.year_of_study else 'N/A'}"

class TeamConfiguration(models.Model):
    round = models.OneToOneField(EventRound, on_delete=models.CASCADE)
    team_configuration_name = models.CharField(max_length=255)    
    min_team_size = models.PositiveIntegerField(default=2)
    max_team_size = models.PositiveIntegerField(default=2)

    # Future work: Proportion/diversity of students depts, yos

    def __str__(self):
        return f"{self.team_configuration_name}"

class JuryPanelConfiguration(models.Model):
    round = models.OneToOneField(EventRound, on_delete=models.CASCADE)

    jury_panel_name = models.CharField(max_length=255)
    jury_panel_description = models.TextField(blank=True, null=True)
    juries = models.ManyToManyField("identity.CustomUser", blank=True)

    judging_window_start = models.DateTimeField()
    judging_window_end = models.DateTimeField()

    manual_override = models.BooleanField(default=False)
    evaluation_criterias = models.ManyToManyField("EvaluationCriteria", blank=True)

    creator = models.ForeignKey("identity.CustomUser", on_delete=models.SET_NULL, null=True, related_name="created_jury_requirements")
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Jury Requirement: {self.jury_panel_name}"
    
class EvaluationCriteria(models.Model):
    criteria_title = models.CharField(max_length=255)
    max_score = models.PositiveIntegerField(default=10)
    weightage = models.FloatField(default=1.0)

    creator = models.ForeignKey("identity.CustomUser", on_delete=models.SET_NULL, null=True, related_name="created_evaluation_criteria")
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Evaluation Criteria: {self.criteria_title}"
    
class FileSubmissionConfiguration(models.Model):
    round = models.OneToOneField(EventRound, on_delete=models.CASCADE)

    purpose = models.CharField(max_length=255)
    allowed_file_types = models.CharField(max_length=255, help_text="Comma-separated list of allowed file extensions (e.g., .pdf,.docx,.xlsx)")
    max_file_size_mb = models.PositiveIntegerField(help_text="Maximum file size in megabytes")
    
    upload_window_start = models.DateTimeField()
    upload_window_end = models.DateTimeField()

    file_template = models.ForeignKey("File", blank=True, null=True, on_delete=models.SET_NULL, related_name="template_for_rounds")


    creator = models.ForeignKey("identity.CustomUser", on_delete=models.SET_NULL, null=True, related_name="created_file_requirements")
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"File Requirement - {self.purpose}"
    
class File(models.Model):
    original_name = models.CharField(max_length=255)
    generated_name = models.CharField(max_length=255, unique=True)
    purpose = models.CharField(max_length=255, blank=True, null=True)

    file_size = models.PositiveIntegerField(help_text="File size in bytes")
    presence_verified = models.BooleanField(default=False)
    public_viewable = models.BooleanField(default=False)

    created_at = models.DateTimeField(auto_now_add=True)
    creator = models.ForeignKey("identity.CustomUser", on_delete=models.SET_NULL, null=True, related_name="created_files")

    def get_public_url(self):
        return f"{os.getenv('ENDPOINT_URL')}/{self.generated_name}"

    def __str__(self):
        return f"{self.original_name} - {self.purpose}"
class SupportFileConfiguration(models.Model):
    round = models.ForeignKey(EventRound, on_delete=models.CASCADE, related_name="support_file_requirements")
    file = models.ForeignKey(File, on_delete=models.CASCADE, related_name="support_file_configurations")
    restrict_registration_until_download = models.BooleanField(default=False)

    def __str__(self):
        return f"Support File Requirement - {self.file.original_name} for {self.round.round_name}"
    
class Cohort(models.Model):
    round = models.OneToOneField(EventRound, on_delete=models.CASCADE)
    cohort_name = models.CharField(max_length=255)
    cohort_description = models.TextField(blank=True, null=True)
    members = models.ManyToManyField("identity.CustomUser", blank=True, related_name="cohorts")


    creator = models.ForeignKey("identity.CustomUser", on_delete=models.SET_NULL, null=True, related_name="created_cohorts")
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Cohort: {self.cohort_name}"
    
class AttendanceConfiguration(models.Model):
    round = models.OneToOneField(EventRound, on_delete=models.CASCADE)
    configuration_name = models.CharField(max_length=255)
    attendance_window_start = models.DateTimeField()
    attendance_window_close = models.DateField()

    manual_override = models.BooleanField(default=False)

    creator = models.ForeignKey("identity.CustomUser", on_delete=models.SET_NULL, null=True, related_name="created_attendance_requirements")
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Attendance Requirement: {self.attendance_requirement_name}"