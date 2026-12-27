from django.core.exceptions import PermissionDenied, ValidationError
from django.utils import timezone

from participate.models import RegistrationMember, RoundFileSubmission
from provision.models import File, FileSubmissionConfiguration


def submission_registration(user, requirement):
    round_obj = requirement.file_submission_manager.round
    members = RegistrationMember.objects.filter(round=round_obj, user=user).select_related("registration")
    registration = members.first()
    if registration:
        return registration.registration
    if round_obj.round_generic == "PROGRESSIVE" and round_obj.previous_round_id:
        # Advancement status is introduced in Phase 4; membership in the configured
        # predecessor is the current qualification signal until that model exists.
        previous_member = RegistrationMember.objects.filter(round=round_obj.previous_round, user=user).exists()
        if previous_member:
            raise ValidationError("Register for this progressive round before submitting files.")
    raise PermissionDenied("You are not a confirmed participant in this round.")


def save_submission(user, requirement_id, file_id):
    requirement = FileSubmissionConfiguration.objects.select_related(
        "file_submission_manager__round",
    ).get(pk=requirement_id)
    now = timezone.now()
    if now < requirement.upload_window_start or now >= requirement.upload_window_end:
        raise ValidationError("The submission window is closed.")
    registration = submission_registration(user, requirement)
    file_obj = File.objects.get(pk=file_id, presence_verified=True)
    allowed_types = {item.strip().lower() for item in requirement.file_mime.split(",") if item.strip()}
    if file_obj.content_type.lower() not in allowed_types:
        raise ValidationError("This file type is not allowed for the submission.")
    if file_obj.file_size > int(float(requirement.max_file_size) * 1024 * 1024):
        raise ValidationError("This file exceeds the submission size limit.")
    submission, _ = RoundFileSubmission.objects.update_or_create(
        file_submission_requirement=requirement,
        registration=registration,
        defaults={"file": file_obj, "submitted_by": user},
    )
    return submission
