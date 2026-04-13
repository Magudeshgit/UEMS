import os
import boto3
from botocore.client import Config
from .models import File
s3_client = boto3.client(
    's3',
   endpoint_url=os.getenv('ENDPOINT_URL'),
   aws_access_key_id=os.getenv('R2_ACCESS_KEY_ID'),
   aws_secret_access_key=os.getenv('R2_SECRET_KEY'),
   config=Config(signature_version='v4', region_name='auto'),
)

def get_presignedurl(filename, type = "get_object"):
    url = s3_client.generate_presigned_url(type, Params={"Bucket":"uems", "Key": filename}, ExpiresIn=3600)
    return url

def create_files(file_details, creator, public_viewable=True):
    return_references = {}
    for file in file_details.keys():
        filedet = file_details[file]
        created_file = File.objects.create(
            original_name = filedet['original_name'],
            generated_name = file,
            purpose = filedet['purpose'],
            file_size = filedet['filesize'],
            creator = creator
            )
        return_references[filedet['purpose']] = created_file
    return return_references

