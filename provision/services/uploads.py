from botocore.exceptions import BotoCoreError, ClientError
from django.core.exceptions import PermissionDenied

from provision.fileHelper import get_presignedurl, s3_client
from provision.models import File, SupportFile

BUCKET_NAME = "uems"
DOWNLOAD_URL_TTL = 300


def inspect_uploaded_object(key, expected_size, expected_content_type):
    try:
        metadata = s3_client.head_object(Bucket=BUCKET_NAME, Key=key)
    except (BotoCoreError, ClientError):
        return False
    actual_size = metadata.get("ContentLength")
    actual_type = str(metadata.get("ContentType") or "").split(";", 1)[0].strip().lower()
    expected_type = (expected_content_type or "application/octet-stream").split(";", 1)[0].strip().lower()
    return actual_size == expected_size and bool(actual_type) and actual_type == expected_type


def confirm_upload(file_obj):
    confirmed = inspect_uploaded_object(
        file_obj.generated_name, file_obj.file_size, file_obj.content_type,
    )
    if confirmed and not file_obj.presence_verified:
        File.objects.filter(pk=file_obj.pk, presence_verified=False).update(presence_verified=True)
        file_obj.presence_verified = True
    return confirmed


def private_download_url(file_obj, user):
    if not file_obj.presence_verified:
        raise FileNotFoundError("The uploaded object has not been verified.")
    if file_obj.public_viewable:
        return file_obj.get_public_url()
    if not getattr(user, "is_authenticated", False):
        raise PermissionDenied
    owns_file = file_obj.creator_id == user.pk or SupportFile.objects.filter(file=file_obj, user=user).exists()
    if not owns_file:
        raise PermissionDenied
    return get_presignedurl(
        file_obj.generated_name, "get_object", expires=DOWNLOAD_URL_TTL,
    )
