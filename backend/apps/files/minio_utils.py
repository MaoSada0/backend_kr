import urllib.parse

import boto3
from django.conf import settings


def get_internal_client():
    return boto3.client(
        's3',
        endpoint_url=f'http://{settings.MINIO_ENDPOINT}',
        aws_access_key_id=settings.MINIO_ACCESS_KEY,
        aws_secret_access_key=settings.MINIO_SECRET_KEY,
        region_name='us-east-1',
    )


def get_external_client():
    return boto3.client(
        's3',
        endpoint_url=settings.MINIO_EXTERNAL_ENDPOINT,
        aws_access_key_id=settings.MINIO_ACCESS_KEY,
        aws_secret_access_key=settings.MINIO_SECRET_KEY,
        region_name='us-east-1',
    )


def ensure_bucket_exists():
    client = get_internal_client()
    try:
        client.head_bucket(Bucket=settings.MINIO_BUCKET)
    except Exception:
        client.create_bucket(Bucket=settings.MINIO_BUCKET)


def upload_file(file_obj, minio_key, mime_type):
    client = get_internal_client()
    client.upload_fileobj(
        file_obj,
        settings.MINIO_BUCKET,
        minio_key,
        ExtraArgs={'ContentType': mime_type},
    )


def delete_file(minio_key):
    client = get_internal_client()
    client.delete_object(Bucket=settings.MINIO_BUCKET, Key=minio_key)


def get_presigned_download_url(minio_key, filename, expires=300):
    client = get_external_client()
    encoded = urllib.parse.quote(filename, safe='')
    disposition = f"attachment; filename*=UTF-8''{encoded}"
    return client.generate_presigned_url(
        'get_object',
        Params={
            'Bucket': settings.MINIO_BUCKET,
            'Key': minio_key,
            'ResponseContentDisposition': disposition,
        },
        ExpiresIn=expires,
    )
