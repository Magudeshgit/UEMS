import os
import boto3
from botocore.client import Config
from .models import File
from .upload_grants import validate_upload_key
s3_client = boto3.client(
    's3',
   endpoint_url=os.getenv('ENDPOINT_URL'),
   aws_access_key_id=os.getenv('R2_ACCESS_KEY_ID'),
   aws_secret_access_key=os.getenv('R2_SECRET_KEY'),
   config=Config(signature_version='v4', region_name='auto'),
)

def get_presignedurl(filename, operation="get_object", *, expires=300,
                     content_type=None, content_length=None):
    params = {"Bucket": "uems", "Key": filename}
    if content_type is not None:
        params["ContentType"] = content_type
    if content_length is not None:
        params["ContentLength"] = content_length
    url = s3_client.generate_presigned_url(
        operation, Params=params, ExpiresIn=expires
    )
    return url

def create_files(file_details, creator, public_viewable=False):
    return_references = {}
    if not isinstance(file_details, dict):
        raise ValueError("File details must be a mapping of upload keys to metadata.")
    validated = []
    for key, file_details_item in file_details.items():
        if not isinstance(file_details_item, dict):
            raise ValueError("File metadata is invalid.")
        try:
            file_size = int(file_details_item["filesize"])
            original_name = file_details_item["original_name"]
            purpose = file_details_item["purpose"]
            content_type = file_details_item.get("content_type") or "application/octet-stream"
        except (KeyError, TypeError, ValueError) as exc:
            raise ValueError("File metadata is invalid.") from exc
        if (file_size < 0 or not isinstance(original_name, str) or not original_name.strip()
                or not isinstance(purpose, str) or not purpose.strip()
                or not isinstance(content_type, str) or not content_type.strip()):
            raise ValueError("File metadata is invalid.")
        validate_upload_key(key, creator, expected_size=file_size, expected_content_type=content_type)
        validated.append((key, original_name, purpose, file_size, content_type))

    from .services.uploads import inspect_uploaded_object
    upload_checks = [
        inspect_uploaded_object(key, file_size, content_type)
        for key, _, _, file_size, content_type in validated
    ]
    if not all(upload_checks):
        for key, original_name, purpose, file_size, content_type in validated:
            File.objects.get_or_create(
                generated_name=key,
                defaults={"original_name": original_name, "purpose": purpose,
                          "file_size": file_size, "content_type": content_type,
                          "creator": creator, "public_viewable": public_viewable,
                          "presence_verified": False},
            )
        raise ValueError("Uploaded object is missing or its stored size or content type does not match.")

    for key, original_name, purpose, file_size, content_type in validated:
        created_file = File.objects.create(
            original_name=original_name,
            generated_name=key,
            purpose=purpose,
            file_size=file_size,
            content_type=content_type,
            creator=creator,
            public_viewable=public_viewable,
            presence_verified=True,
        )
        return_references[purpose] = created_file
    return return_references

