"""
Private photo storage in S3-compatible object storage (production phase P6): MinIO on the server, or a cloud bucket
in India. Photos are never public: each link the API hands out is signed and expires after an hour.

The backend talks to the store on the internal network (S3_ENDPOINT, e.g. http://minio:9000) but browsers must
reach it on a public address (S3_PUBLIC_ENDPOINT: http://localhost:9000 on a laptop, https://<site> on the server,
where Nginx forwards /<bucket>/ to MinIO). Signing a link needs no network call, so links are signed for the public
address.
"""

from django.conf import settings
from storages.backends.s3 import S3Storage
from storages.utils import clean_name


class PrivateMediaStorage(S3Storage):
    default_acl = None  # the bucket stays private
    querystring_auth = True
    file_overwrite = False

    _public = None

    def _public_client(self):
        if PrivateMediaStorage._public is None:
            import boto3
            from botocore.client import Config

            PrivateMediaStorage._public = boto3.client(
                "s3", endpoint_url=settings.S3_PUBLIC_ENDPOINT, aws_access_key_id=settings.AWS_ACCESS_KEY_ID,
                aws_secret_access_key=settings.AWS_SECRET_ACCESS_KEY, region_name=settings.AWS_S3_REGION_NAME,
                config=Config(signature_version="s3v4", s3={"addressing_style": "path"}))
        return PrivateMediaStorage._public

    def url(self, name, parameters=None, expire=None, http_method=None):
        if not settings.S3_PUBLIC_ENDPOINT:
            return super().url(name, parameters, expire, http_method)
        return self._public_client().generate_presigned_url(
            "get_object", Params={"Bucket": self.bucket_name, "Key": self._normalize_name(clean_name(name))},
            ExpiresIn=expire or self.querystring_expire)
