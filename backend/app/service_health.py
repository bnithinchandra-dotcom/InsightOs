import logging
from os import getenv

from redis import Redis
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from minio import Minio

from app.database import engine
from app.local_paths import is_desktop_runtime
from app.storage import get_storage_client


logger = logging.getLogger(__name__)


def check_database() -> bool:
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))

        return True
    except SQLAlchemyError as error:
        logger.warning("Database health check failed (%s)", type(error).__name__)
        return False


def check_redis() -> bool:
    if is_desktop_runtime():
        return True
    redis_url = getenv("REDIS_URL")
    if not redis_url:
        redis_url = (
            f"redis://{getenv('REDIS_HOST', 'redis')}:"
            f"{getenv('REDIS_PORT', '6379')}/0"
        )

    try:
        with Redis.from_url(
            redis_url,
            socket_connect_timeout=2,
            socket_timeout=2,
        ) as client:
            return bool(client.ping())
    except Exception as error:
        logger.warning("Redis health check failed (%s)", type(error).__name__)
        return False


def check_storage() -> tuple[bool, dict[str, str]]:
    buckets = {
        getenv("MINIO_RAW_BUCKET", "insightos-raw"): "unavailable",
        getenv("MINIO_PROCESSED_BUCKET", "insightos-processed"): "unavailable",
        getenv("MINIO_EXPORTS_BUCKET", "insightos-exports"): "unavailable",
    }

    try:
        if is_desktop_runtime():
            client = get_storage_client()
        else:
            client = Minio(
                getenv("MINIO_ENDPOINT", "minio:9000"),
                access_key=getenv("MINIO_ACCESS_KEY", "minioadmin"),
                secret_key=getenv("MINIO_SECRET_KEY", "minioadmin"),
                secure=getenv("MINIO_SECURE", "false").lower() == "true",
            )

        all_available = True
        for bucket in buckets:
            if client.bucket_exists(bucket):
                buckets[bucket] = "available"
            else:
                all_available = False

        return all_available, buckets
    except Exception as error:
        logger.warning("Object storage health check failed (%s)", type(error).__name__)
        return False, buckets
