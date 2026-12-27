import csv
import io

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db.models import Q

from provision.models import Cohort, RegistrationConfiguration


def add_cohort_emails(cohort, csv_text):
    if cohort.pk is None:
        raise ValidationError("Save the cohort before adding members.")
    User = get_user_model()
    rows = csv.reader(io.StringIO(csv_text or ""))
    emails, unknown, duplicates, seen = [], [], [], set()
    for row in rows:
        for raw in row:
            email = raw.strip().casefold()
            if not email or email in {"email", "email address"}:
                continue
            if email in seen:
                duplicates.append(email)
            else:
                seen.add(email)
                emails.append(email)
    email_query = Q()
    for email in emails:
        email_query |= Q(email__iexact=email)
    matched_users = User.objects.filter(email_query) if emails else User.objects.none()
    users = {user.email.casefold(): user for user in matched_users}
    for email in emails:
        if email not in users:
            unknown.append(email)
    cohort.members.add(*(users[email] for email in emails if email in users))
    return {"added": [email for email in emails if email in users], "unknown": unknown, "duplicates": duplicates}


def delete_cohort(cohort, actor, event):
    if RegistrationConfiguration.objects.filter(only_cohort_registration=cohort).exists():
        raise ValidationError("This cohort is used by a registration configuration and cannot be deleted.")
    from audit.services import record
    record(actor, "cohort.delete", cohort, event=event)
    cohort.delete()
