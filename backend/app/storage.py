from __future__ import annotations

import json
import os
import re
import tempfile
from pathlib import Path, PurePosixPath
from types import SimpleNamespace
from typing import BinaryIO, Iterable, Iterator

from minio import Minio
from minio.error import S3Error

from app.local_paths import get_data_directory, is_desktop_runtime


_BUCKET_PATTERN = re.compile(r"^[a-z0-9][a-z0-9.-]{0,62}$")
_METADATA_SUFFIX = ".insightos-metadata.json"
_COPY_CHUNK_BYTES = 1024 * 1024


class FilesystemObjectStore:
    def __init__(self, root: Path) -> None:
        self._root = root.resolve()
        self._root.mkdir(parents=True, exist_ok=True)

    def _bucket_path(self, bucket: str) -> Path:
        if not isinstance(bucket, str) or not _BUCKET_PATTERN.fullmatch(bucket):
            raise ValueError("Invalid storage bucket name.")
        return self._root / bucket

    def _object_path(self, bucket: str, key: str, *, allow_prefix: bool = False) -> Path:
        if (
            not isinstance(key, str)
            or not key
            or "\\" in key
            or key.startswith("/")
            or (not allow_prefix and key.endswith("/"))
        ):
            raise ValueError("Invalid storage object key.")
        parts = PurePosixPath(key).parts
        if any(part in {"", ".", ".."} for part in parts):
            raise ValueError("Invalid storage object key.")
        if not allow_prefix and parts[-1].endswith(_METADATA_SUFFIX):
            raise ValueError("Storage object key uses a reserved metadata suffix.")

        bucket_path = self._bucket_path(bucket).resolve()
        path = (bucket_path.joinpath(*parts)).resolve()
        if os.path.commonpath((str(bucket_path), str(path))) != str(bucket_path):
            raise ValueError("Storage object key escapes its bucket.")
        return path

    @staticmethod
    def _missing_object(bucket: str, key: str) -> S3Error:
        return S3Error(
            None,
            "NoSuchKey",
            "The requested object does not exist.",
            f"/{bucket}/{key}",
            None,
            None,
            bucket,
            key,
        )

    def bucket_exists(self, bucket: str) -> bool:
        return self._bucket_path(bucket).is_dir()

    def make_bucket(self, bucket: str) -> None:
        self._bucket_path(bucket).mkdir(parents=True, exist_ok=True)

    def put_object(
        self,
        bucket: str,
        key: str,
        data: BinaryIO,
        length: int,
        content_type: str | None = None,
        metadata: dict[str, str] | None = None,
    ) -> None:
        del content_type
        destination = self._object_path(bucket, key)
        if not self.bucket_exists(bucket):
            raise S3Error(
                None,
                "NoSuchBucket",
                "The requested bucket does not exist.",
                f"/{bucket}",
                None,
                None,
                bucket,
            )
        if isinstance(length, bool) or not isinstance(length, int) or length < 0:
            raise ValueError("Storage object length must be a non-negative integer.")

        destination.parent.mkdir(parents=True, exist_ok=True)
        temporary_path: str | None = None
        try:
            with tempfile.NamedTemporaryFile(
                mode="wb",
                prefix=".insightos-upload-",
                dir=destination.parent,
                delete=False,
            ) as output:
                temporary_path = output.name
                remaining = length
                while remaining:
                    chunk = data.read(min(_COPY_CHUNK_BYTES, remaining))
                    if not chunk:
                        raise OSError("Storage upload ended before the declared length.")
                    output.write(chunk)
                    remaining -= len(chunk)
            os.replace(temporary_path, destination)
            temporary_path = None
            self._write_metadata(destination, metadata or {})
        finally:
            if temporary_path is not None and os.path.exists(temporary_path):
                os.unlink(temporary_path)

    @staticmethod
    def _write_metadata(destination: Path, metadata: dict[str, str]) -> None:
        normalized = {
            (
                key.lower()
                if key.lower().startswith("x-amz-meta-")
                else f"x-amz-meta-{key.lower()}"
            ): str(value)
            for key, value in metadata.items()
        }
        metadata_path = destination.with_name(destination.name + _METADATA_SUFFIX)
        temporary_path: str | None = None
        try:
            with tempfile.NamedTemporaryFile(
                mode="w",
                encoding="utf-8",
                prefix=".insightos-metadata-",
                dir=destination.parent,
                delete=False,
            ) as output:
                temporary_path = output.name
                json.dump(normalized, output, ensure_ascii=False, separators=(",", ":"))
            os.replace(temporary_path, metadata_path)
            temporary_path = None
        finally:
            if temporary_path is not None and os.path.exists(temporary_path):
                os.unlink(temporary_path)

    def stat_object(self, bucket: str, key: str):
        path = self._object_path(bucket, key)
        if not path.is_file():
            raise self._missing_object(bucket, key)
        metadata_path = path.with_name(path.name + _METADATA_SUFFIX)
        metadata = {}
        if metadata_path.is_file():
            with metadata_path.open("r", encoding="utf-8") as source:
                metadata = json.load(source)
            if not isinstance(metadata, dict):
                raise ValueError("Stored object metadata is invalid.")
        return SimpleNamespace(size=path.stat().st_size, metadata=metadata)

    def get_object(self, bucket: str, key: str):
        path = self._object_path(bucket, key)
        try:
            return path.open("rb")
        except FileNotFoundError:
            raise self._missing_object(bucket, key) from None

    def remove_object(self, bucket: str, key: str) -> None:
        path = self._object_path(bucket, key)
        try:
            path.unlink()
        except FileNotFoundError:
            raise self._missing_object(bucket, key) from None
        metadata_path = path.with_name(path.name + _METADATA_SUFFIX)
        if metadata_path.exists():
            metadata_path.unlink()

    def list_objects(
        self,
        bucket: str,
        prefix: str = "",
        recursive: bool = False,
    ) -> Iterator[SimpleNamespace]:
        del recursive
        bucket_path = self._bucket_path(bucket)
        if not bucket_path.is_dir():
            return iter(())
        if prefix:
            prefix_path = self._object_path(bucket, prefix.rstrip("/"), allow_prefix=True)
            search_root = prefix_path if prefix_path.is_dir() else prefix_path.parent
        else:
            search_root = bucket_path

        def iterate() -> Iterator[SimpleNamespace]:
            for path in search_root.rglob("*"):
                if (
                    not path.is_file()
                    or path.name.endswith(_METADATA_SUFFIX)
                    or path.name.startswith(".insightos-")
                ):
                    continue
                object_name = path.relative_to(bucket_path).as_posix()
                if object_name.startswith(prefix):
                    yield SimpleNamespace(object_name=object_name, is_dir=False)

        return iterate()

    def remove_objects(self, bucket: str, objects: Iterable[object]):
        def remove() -> Iterator[S3Error]:
            for item in objects:
                key = getattr(item, "name", None)
                if not isinstance(key, str):
                    continue
                try:
                    self.remove_object(bucket, key)
                except S3Error as error:
                    yield error

        return remove()


def get_storage_client():
    if is_desktop_runtime():
        configured_root = os.getenv("INSIGHTOS_STORAGE_PATH", "").strip()
        root = (
            Path(configured_root).expanduser()
            if configured_root
            else get_data_directory() / "objects"
        )
        return FilesystemObjectStore(root)
    return Minio(
        os.getenv("MINIO_ENDPOINT", "minio:9000"),
        access_key=os.getenv("MINIO_ACCESS_KEY"),
        secret_key=os.getenv("MINIO_SECRET_KEY"),
        secure=os.getenv("MINIO_SECURE", "false").lower() in {"1", "true", "yes"},
    )
