from datetime import timedelta

from celery import shared_task
from botocore.exceptions import BotoCoreError, ClientError
from django.utils import timezone

from provision.fileHelper import s3_client
from provision.models import File


@shared_task
def cleanup_unconfirmed_uploads():
    """Delete abandoned upload objects and records after the 24-hour grace period."""
    cutoff = timezone.now() - timedelta(hours=24)
    stale_files = File.objects.filter(presence_verified=False, created_at__lt=cutoff)
    deleted = 0
    for file_obj in stale_files.iterator():
        try:
            s3_client.delete_object(Bucket="uems", Key=file_obj.generated_name)
        except (BotoCoreError, ClientError):
            # Keep the row so a later beat run can retry the storage deletion.
            continue
        file_obj.delete()
        deleted += 1
    return deleted
