from os import getenv

from minio import Minio

from app.storage import get_storage_client
from app.local_paths import is_desktop_runtime


def initialize_storage_buckets() -> None:
    if is_desktop_runtime():
        client = get_storage_client()
    else:
        client = Minio(
            getenv("MINIO_ENDPOINT", "minio:9000"),
            access_key=getenv("MINIO_ACCESS_KEY", "minioadmin"),
            secret_key=getenv("MINIO_SECRET_KEY", "minioadmin"),
            secure=getenv("MINIO_SECURE", "false").lower() == "true",
        )
    buckets = (
        getenv("MINIO_RAW_BUCKET", "insightos-raw"),
        getenv("MINIO_PROCESSED_BUCKET", "insightos-processed"),
        getenv("MINIO_EXPORTS_BUCKET", "insightos-exports"),
    )
    for bucket in buckets:
        if not client.bucket_exists(bucket):
            client.make_bucket(bucket)


if __name__ == "__main__":
    initialize_storage_buckets()
