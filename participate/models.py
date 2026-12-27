from django.db import models
from provision.models import EventRound

class MemberMap(models.Model):
    role_name = models.CharField(max_length=255)
    member = models.ForeignKey("identity.CustomUser", on_delete=models.CASCADE, related_name="member_maps")
    consented = models.BooleanField(default=False)

    def __str__(self):
        return f"{self.member.get_full_name()} - {self.role_name}"
    
class Team(models.Model):
    team_name = models.CharField(max_length=255)
    team_lead = models.ForeignKey("identity.CustomUser", on_delete=models.CASCADE, related_name="team_lead")
    member_map = models.ManyToManyField("MemberMap", blank=True)
    
    creator = models.ForeignKey("identity.CustomUser", on_delete=models.SET_NULL, null=True, related_name="created_teams")
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):        
        return f"{self.team_name} - Lead: {self.team_lead.get_full_name() if self.team_lead else 'No Lead'}"


class Registration(models.Model):
    round = models.ForeignKey(EventRound, on_delete=models.CASCADE, related_name="registrations")
    registrar = models.ForeignKey("identity.CustomUser", on_delete=models.CASCADE, related_name="registrations")
    team = models.ForeignKey(Team, on_delete=models.CASCADE, related_name="registrations", null=True, blank=True)

    timestamp = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.registrar.get_full_name()} - {self.round.round_name} Registration"


class RegistrationRequest(models.Model):
    class Status(models.TextChoices):
        PENDING = "PENDING", "Pending"
        CONVERTED = "CONVERTED", "Converted"
        CANCELLED = "CANCELLED", "Cancelled"
        EXPIRED = "EXPIRED", "Expired"

    round = models.ForeignKey(EventRound, on_delete=models.CASCADE, related_name="registration_requests")
    leader = models.ForeignKey("identity.CustomUser", on_delete=models.CASCADE, related_name="registration_requests")
    team_name = models.CharField(max_length=255)
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.PENDING)
    registration = models.ForeignKey(
        Registration, on_delete=models.SET_NULL, null=True, blank=True,
        related_name="source_request",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"{self.team_name} - {self.get_status_display()}"


class RegistrationInvite(models.Model):
    class Status(models.TextChoices):
        INVITED = "INVITED", "Invited"
        ACCEPTED = "ACCEPTED", "Accepted"
        DECLINED = "DECLINED", "Declined"
        REVOKED = "REVOKED", "Revoked"

    request = models.ForeignKey(RegistrationRequest, on_delete=models.CASCADE, related_name="invites")
    email = models.EmailField()
    user = models.ForeignKey(
        "identity.CustomUser", on_delete=models.SET_NULL, null=True, blank=True,
        related_name="registration_invites",
    )
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.INVITED)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=("request", "email"), name="uniq_registration_invite_request_email"),
        ]

    def __str__(self):
        return f"{self.email} - {self.get_status_display()}"


class RegistrationMember(models.Model):
    registration = models.ForeignKey(Registration, on_delete=models.CASCADE, related_name="members")
    round = models.ForeignKey(EventRound, on_delete=models.CASCADE, related_name="registration_members")
    user = models.ForeignKey("identity.CustomUser", on_delete=models.CASCADE, related_name="registration_memberships")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=("round", "user"), name="uniq_registration_member_round_user"),
        ]

    def __str__(self):
        return f"{self.user.get_full_name()} - {self.round.round_name} Registration Member"
    
class RoundFileSubmission(models.Model):
    file_submission_requirement = models.ForeignKey("provision.FileSubmissionConfiguration", on_delete=models.CASCADE, related_name="file_submissions")
    file = models.ForeignKey("provision.File", on_delete=models.CASCADE, related_name="file_submissions")

    timestamp = models.DateTimeField(auto_now_add=True)
    registration = models.ForeignKey(Registration, on_delete=models.CASCADE, related_name="file_submissions")
    submitted_by = models.ForeignKey("identity.CustomUser", on_delete=models.PROTECT, related_name="round_file_submissions", null=True, blank=True)

    def __str__(self):
        return f"{self.registration.registrar.get_full_name()} - {self.file.original_name} Submission"
    
class SupportFileAcknowledgement(models.Model):
    support_file_requirement = models.ForeignKey("provision.SupportFileEventConfiguration", on_delete=models.CASCADE, related_name="acknowledgements")
    registration = models.ForeignKey(Registration, on_delete=models.CASCADE, related_name="support_file_acknowledgements", null=True, blank=True)
    user = models.ForeignKey("identity.CustomUser", on_delete=models.CASCADE, related_name="support_file_acknowledgements", null=True, blank=True)
    acknowledged = models.BooleanField(default=False)
    timestamp = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(
            fields=("support_file_requirement", "user"), name="uniq_support_ack_requirement_user",
        )]

    def __str__(self):
        return f"{self.registration.registrar.get_full_name()} - {self.support_file_requirement.file.original_name} Acknowledgement: {'Acknowledged' if self.acknowledged else 'Not Acknowledged'}"

class AttendanceLog(models.Model):
    attendance_configuration = models.ForeignKey("provision.AttendanceConfiguration", on_delete=models.RESTRICT, related_name="attendance_logs")
    registration = models.ForeignKey(Registration, on_delete=models.CASCADE, related_name="attendance_logs")
    user = models.ForeignKey("identity.CustomUser", on_delete=models.CASCADE, related_name="attendance_logs")   
    check_in = models.DateTimeField()
    check_out = models.DateTimeField(null=True, blank=True)

    timestamp = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(
            fields=("attendance_configuration", "user"), name="uniq_attendance_config_user",
        )]

    def __str__(self):
        return f"{self.user.get_full_name()} - {self.attendance_configuration.configuration_name} Attendance Log"
