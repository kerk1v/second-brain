from __future__ import annotations

from typing import Any, Protocol

import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError

from app.config import Settings
from app.errors import ProblemException


class StorageLike(Protocol):
    def presign_put(self, key: str, content_type: str, expires: int) -> str: ...
    def head_object(self, key: str) -> dict[str, Any] | None: ...
    def presign_get(
        self,
        key: str,
        expires: int,
        *,
        filename: str,
        content_type: str,
        inline: bool,
    ) -> str: ...
    def delete_object(self, key: str) -> None: ...
    def get_object(self, key: str) -> tuple[bytes, str]: ...
    def put_object(self, key: str, data: bytes, content_type: str) -> None: ...


class S3Storage:
    def __init__(self, settings: Settings) -> None:
        if not (
            settings.s3_endpoint
            and settings.s3_bucket
            and settings.s3_access_key_id
            and settings.s3_secret_access_key
        ):
            raise ValueError("S3 storage settings are incomplete")
        self.settings = settings
        self.bucket = settings.s3_bucket
        self._ops = self._make_client(
            settings.s3_endpoint, settings.s3_access_key_id, settings.s3_secret_access_key
        )
        self._signer = self._make_client(
            settings.s3_signing_endpoint or settings.s3_endpoint,
            settings.s3_access_key_id,
            settings.s3_secret_access_key,
        )

    def _make_client(self, endpoint: str, access_key: str, secret_key: str):
        return boto3.client(
            "s3",
            endpoint_url=endpoint,
            region_name=self.settings.s3_region,
            aws_access_key_id=access_key,
            aws_secret_access_key=secret_key,
            config=Config(
                signature_version="s3v4",
                s3={"addressing_style": "path" if self.settings.s3_path_style else "auto"},
            ),
        )

    def presign_put(self, key: str, content_type: str, expires: int) -> str:
        try:
            return self._signer.generate_presigned_url(
                "put_object",
                Params={
                    "Bucket": self.bucket,
                    "Key": key,
                    "ContentType": content_type,
                },
                ExpiresIn=expires,
            )
        except (BotoCoreError, ClientError) as exc:
            raise ProblemException(
                503, "storage-unavailable", "Object storage is unavailable"
            ) from exc

    def head_object(self, key: str) -> dict[str, Any] | None:
        try:
            response = self._ops.head_object(Bucket=self.bucket, Key=key)
        except ClientError as exc:
            code = str(exc.response.get("Error", {}).get("Code", ""))
            if code in ("404", "NoSuchKey", "NotFound"):
                return None
            raise ProblemException(
                503, "storage-unavailable", "Object storage is unavailable"
            ) from exc
        return {
            "size": int(response.get("ContentLength", 0)),
            "content_type": response.get("ContentType", ""),
        }

    def presign_get(
        self,
        key: str,
        expires: int,
        *,
        filename: str,
        content_type: str,
        inline: bool,
    ) -> str:
        disposition = "inline" if inline else "attachment"
        safe_name = filename.replace('"', "")
        try:
            return self._signer.generate_presigned_url(
                "get_object",
                Params={
                    "Bucket": self.bucket,
                    "Key": key,
                    "ResponseContentType": content_type,
                    "ResponseContentDisposition": f'{disposition}; filename="{safe_name}"',
                },
                ExpiresIn=expires,
            )
        except (BotoCoreError, ClientError) as exc:
            raise ProblemException(
                503, "storage-unavailable", "Object storage is unavailable"
            ) from exc

    def delete_object(self, key: str) -> None:
        try:
            self._ops.delete_object(Bucket=self.bucket, Key=key)
        except (BotoCoreError, ClientError):
            pass

    def get_object(self, key: str) -> tuple[bytes, str]:
        try:
            response = self._ops.get_object(Bucket=self.bucket, Key=key)
        except (BotoCoreError, ClientError) as exc:
            raise ProblemException(404, "object-not-found", "Stored object not found") from exc
        return response["Body"].read(), response.get("ContentType", "")

    def put_object(self, key: str, data: bytes, content_type: str) -> None:
        try:
            self._ops.put_object(Bucket=self.bucket, Key=key, Body=data, ContentType=content_type)
        except (BotoCoreError, ClientError) as exc:
            raise ProblemException(
                503, "storage-unavailable", "Object storage is unavailable"
            ) from exc
