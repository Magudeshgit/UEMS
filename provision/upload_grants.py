import uuid

from django.core import signing


UPLOAD_GRANT_MAX_AGE = 15 * 60
UPLOAD_SIGNING_SALT = "provision.upload-grant.v1"


def _upload_signer():
    return signing.TimestampSigner(salt=UPLOAD_SIGNING_SALT)


def issue_upload_key(user_id, size, content_type="application/octet-stream"):
    return _upload_signer().sign_object({
        "user_id": user_id,
        "upload_id": uuid.uuid4().hex,
        "size": size,
        "content_type": content_type,
    })


def validate_upload_key(key, creator, expected_size=None, expected_content_type=None):
    """Return the signed upload details or raise ValueError for an invalid grant."""
    try:
        details = _upload_signer().unsign_object(key, max_age=UPLOAD_GRANT_MAX_AGE)
    except (signing.BadSignature, TypeError, ValueError) as exc:
        raise ValueError("Upload key is invalid or expired.") from exc
    if details.get("user_id") != creator.pk:
        raise ValueError("Upload key was not issued to this user.")
    if expected_size is not None and details.get("size") != expected_size:
        raise ValueError("Submitted file size does not match its upload grant.")
    if expected_content_type is not None and details.get("content_type") != expected_content_type:
        raise ValueError("Submitted content type does not match its upload grant.")
    return details
