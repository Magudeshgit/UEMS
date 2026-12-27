from django.db import models
from django.contrib.auth.models import AbstractUser
from django.utils.translation import gettext_lazy as _
from .authmanager import CustomUserManager
from django.contrib.contenttypes.models import ContentType
from django.db.models import Q
from provision.models import Event
from django.contrib.auth.models import Group
import uuid

"""
The actors in the portal are discretized into 3 categories
1. Internal Student (MCET)
2. External Student (Other College)
3. Faculty / Event Jury (Both Internal & External)

Each of these categories have their own model below, 
while each one extends CustomUser.
1. Internal Student(MCET) - StudentProfile
2. External Student(Other College) - ExternalStudentProfile 
3. Faculty / Event Jury - FacultyProfile

CustomUser stands as the superior truth, 
and other models complement its functionality for identifcation
"""

class BaseConfiguration(models.Model):
    configuration_name = models.CharField(max_length=200, null=True, blank=True)

    close_all_signup = models.BooleanField(default=False)
    close_all_signin = models.BooleanField(default=False)
    under_maintenance = models.BooleanField(default=False)

    allow_external_student_signup = models.BooleanField(default=False)
    allow_internal_student_signup = models.BooleanField(default=True)
    allow_faculty_signup = models.BooleanField(default=True)
    
    allow_external_student_signin = models.BooleanField(default=False)
    allow_internal_student_signin = models.BooleanField(default=True)
    allow_faculty_signin = models.BooleanField(default=True)

    mandate_verification = models.BooleanField(default=False)
    active = models.BooleanField(default=False, unique=True)
    timestamp = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.configuration_name or f"Configuration {self.pk}"




class CustomUser(AbstractUser):
    username = None
    gender_choice = [
        ('male', 'Male'),
        ('female', 'Female'),
    ]
    contact = models.CharField(max_length=10)
    gender = models.CharField(max_length=10, choices=gender_choice)
    internal_member = models.BooleanField(default=True)
    email = models.EmailField(_("email_address"), unique=True)
    verified = models.BooleanField(default=False)

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = []

    objects = CustomUserManager()

    def get_user_type(self):
        if hasattr(self, "studentprofile"):
            return "student"
        elif hasattr(self, "facultyprofile"):
            return "faculty"
        elif hasattr(self, "externalstudentprofile"):
            return "external_student"
        else:
            return "unknown"
    
    def is_organizer(self):
        return self.groups.filter(name="organizer").exists()

    def __str__(self):
        return f"{self.first_name} {self.last_name}" 

class Department(models.Model):
    name = models.CharField(max_length=100)
    hod = models.ForeignKey(CustomUser, on_delete=models.CASCADE, null=True, blank=True)
    dept_pseudo = models.CharField(max_length=10)
    department_association_name = models.CharField(max_length=100, null=True, blank=True)

    def __str__(self):
        return self.name

class StudentProfile(models.Model):
    user = models.OneToOneField(CustomUser, on_delete=models.CASCADE)
    year_of_study = models.ForeignKey("identity.YearOfStudy", on_delete=models.RESTRICT)
    register_number = models.CharField(max_length=10)
    cgpa = models.FloatField(null=True, blank=True)
    is_ug = models.BooleanField(default=True)
    department = models.ForeignKey(Department, on_delete=models.CASCADE)

    def __str__(self):
        return self.user.email

class FacultyProfile(models.Model):
    prefix_choices = [
        ('dr', 'Dr'),
        ('ms', 'Ms'),
        ('mr', 'Mr'),
        ('mrs', 'Mrs'),
    ]
    designation_choices = [
        ('Professor', 'Professor'),
        ('Associate Professor(SG)', 'Associate Professor(SG)'),
        ('Associate Professor(SS)', 'Associate Professor(SS)'),
        ('Assistant Professor', 'Assistant Professor'),
        ('Not Applicable', 'Not Applicable')
    ]
    user = models.OneToOneField(CustomUser, on_delete=models.CASCADE)
    designation = models.CharField(max_length=100, choices=designation_choices)
    department = models.ForeignKey(Department, on_delete=models.CASCADE)
    name_prefix = models.CharField(max_length=10, choices=prefix_choices)

    def __str__(self) -> str:
        return self.user.first_name + " " + self.user.last_name

class ExternalStudentProfile(models.Model):
    user = models.OneToOneField(CustomUser, on_delete=models.CASCADE)

    year_of_study = models.ForeignKey("identity.YearOfStudy", on_delete=models.RESTRICT)
    register_number = models.CharField(max_length=10)
    is_ug = models.BooleanField(default=True)
    department = models.ForeignKey(Department, on_delete=models.CASCADE)

    state = models.CharField(max_length=100)
    country = models.CharField(max_length=100, default="India")
    institution_name = models.CharField(max_length=100)

    def __str__(self):
        return self.user.first_name + " " + self.user.last_name
    
class YearOfStudy(models.Model):
    name = models.CharField(max_length=50)
    roll_no_validator = models.CharField(max_length=100, null=True, blank=True)
    email_validator = models.CharField(max_length=100, null=True, blank=True, default="^[a-zA-Z0-9._%+-]+@mcet.in$")

    def __str__(self):
        return self.name
    
class AccessControl(models.Model):
    user = models.ForeignKey(CustomUser, on_delete=models.PROTECT, null=True, blank=True)
    content_type = models.ForeignKey(ContentType, 
                                     on_delete=models.CASCADE,
                                     )
    object_id = models.BigIntegerField(null=True)
    event = models.ForeignKey(Event, on_delete=models.CASCADE, null=True, blank=True)
    
    name = models.CharField(max_length=100, null=True, blank=True)
    code_name = models.CharField(max_length=100)
    granted_by = models.ForeignKey(CustomUser, on_delete=models.CASCADE, related_name="granted_by", null=True, blank=True)

    def __str__(self):
        return f"{self.user.first_name} {self.user.last_name} - {self.code_name}" if self.user else self.code_name 
    
class AccessControlMap(models.Model):
    acls = models.ManyToManyField(AccessControl)
    name = models.CharField(max_length=100)
    creator = models.ForeignKey(CustomUser, on_delete=models.CASCADE, related_name="aclmap_creator", null=True, blank=True)

    def process_user_attachment(self, user):
        self.acls.update(user=user)
        self.name = f"Access Control Map for {user.first_name} {user.last_name}"
        self.save()

    def __str__(self):
        return self.name
    
class UserInvitation(models.Model):
    uuid = models.UUIDField(default=uuid.uuid4, editable=False, unique=True)
    email = models.EmailField()
    invited_by = models.ForeignKey(CustomUser, on_delete=models.CASCADE, related_name="invited_by")
    event = models.ForeignKey(Event, on_delete=models.CASCADE, null=True, blank=True)
    accepted = models.BooleanField(default=False)
    timestamp = models.DateTimeField(auto_now=True)

    context_model = models.ForeignKey(ContentType, on_delete=models.CASCADE, null=True, blank=True)
    context_object_id = models.BigIntegerField(null=True, blank=True)
    purpose = models.CharField(max_length=200, null=True, blank=True)

    
    def __str__(self):
        return f"{self.email} invited by {self.invited_by.first_name} {self.invited_by.last_name} for {self.event.event_name}"
class Notification(models.Model):
    user = models.ForeignKey(CustomUser, on_delete=models.SET_NULL, null=True, blank=True, related_name="notifications")
    recipient_email = models.EmailField()
    template = models.CharField(max_length=255)
    context = models.JSONField(default=dict)
    dedupe_key = models.CharField(max_length=255, unique=True)
    read_at = models.DateTimeField(null=True, blank=True, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Notification {self.pk} to {self.recipient_email}"


class EmailLog(models.Model):
    STATUS_CHOICES = [
        ("queued", "Queued"),
        ("sending", "Sending"),
        ("retrying", "Retrying"),
        ("sent", "Sent"),
        ("failed", "Failed"),
    ]
    notification = models.OneToOneField(Notification, on_delete=models.CASCADE, related_name="email_log")
    status = models.CharField(max_length=16, choices=STATUS_CHOICES, default="queued")
    attempt_count = models.PositiveIntegerField(default=0)
    last_error = models.TextField(blank=True)
    sent_at = models.DateTimeField(null=True, blank=True)
    updated_at = models.DateTimeField(auto_now=True)


class EmailQuota(models.Model):
    id = models.PositiveSmallIntegerField(primary_key=True, default=1, editable=False)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return "Rolling SMTP recipient quota lock"


class EmailQuotaReservation(models.Model):
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    def __str__(self):
        return f"Email {self.notification_id}: {self.status}"
