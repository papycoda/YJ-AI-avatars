import asyncio
import hashlib
import mimetypes
import os
import tempfile
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Protocol

from pymongo import AsyncMongoClient, ReturnDocument
from pymongo.errors import DuplicateKeyError

from config import Settings
from model import AvatarMetadata

IMAGE_SUFFIXES = {".jpg", ".jpeg", ".png"}


class AvatarAlreadyExistsError(Exception):
    pass


class AvatarNotFoundError(Exception):
    pass


@dataclass(frozen=True)
class StoredAvatar:
    metadata: AvatarMetadata
    data: bytes


class AvatarStore(Protocol):
    async def prepare(self) -> None: ...

    async def ping(self) -> bool: ...

    async def close(self) -> None: ...

    async def create(self, filename: str, content_type: str, data: bytes) -> AvatarMetadata: ...

    async def list(self) -> list[AvatarMetadata]: ...

    async def get(self, filename: str) -> StoredAvatar | None: ...

    async def update(self, filename: str, content_type: str, data: bytes) -> AvatarMetadata: ...

    async def delete(self, filename: str) -> None: ...


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _now() -> datetime:
    return datetime.now(UTC)


def _metadata(
    filename: str,
    content_type: str,
    data: bytes,
    *,
    created_at: datetime | None = None,
    updated_at: datetime | None = None,
) -> AvatarMetadata:
    timestamp = _now()
    return AvatarMetadata(
        filename=filename,
        content_type=content_type,
        size_bytes=len(data),
        sha256=_sha256(data),
        created_at=created_at or timestamp,
        updated_at=updated_at or timestamp,
    )


class FilesystemAvatarStore:
    """Async facade over atomic, thread-offloaded filesystem operations."""

    def __init__(self, root: Path):
        self.root = root.resolve()
        self.metadata_root = self.root / ".metadata"

    async def prepare(self) -> None:
        await asyncio.to_thread(self._prepare_sync)

    def _prepare_sync(self) -> None:
        self.root.mkdir(parents=True, exist_ok=True)
        self.metadata_root.mkdir(parents=True, exist_ok=True)

    async def ping(self) -> bool:
        return await asyncio.to_thread(self.root.is_dir)

    async def close(self) -> None:
        return None

    def _path(self, filename: str) -> Path:
        candidate = (self.root / filename).resolve()
        if candidate.parent != self.root:
            raise ValueError("Filename escapes the avatar directory")
        return candidate

    def _metadata_path(self, filename: str) -> Path:
        return self.metadata_root / f"{filename}.json"

    def _write_atomic(self, path: Path, data: bytes) -> None:
        descriptor, temp_name = tempfile.mkstemp(prefix=f".{path.name}.", dir=self.root)
        try:
            with os.fdopen(descriptor, "wb") as handle:
                handle.write(data)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temp_name, path)
        except Exception:
            if os.path.exists(temp_name):
                os.unlink(temp_name)
            raise

    def _write_metadata(self, value: AvatarMetadata) -> None:
        path = self._metadata_path(value.filename)
        payload = value.model_dump_json(indent=2).encode("utf-8")
        descriptor, temp_name = tempfile.mkstemp(prefix=f".{path.name}.", dir=self.metadata_root)
        try:
            with os.fdopen(descriptor, "wb") as handle:
                handle.write(payload)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temp_name, path)
        except Exception:
            if os.path.exists(temp_name):
                os.unlink(temp_name)
            raise

    def _read_metadata(self, filename: str, data: bytes, path: Path) -> AvatarMetadata:
        metadata_path = self._metadata_path(filename)
        if metadata_path.is_file():
            return AvatarMetadata.model_validate_json(metadata_path.read_text(encoding="utf-8"))

        modified = datetime.fromtimestamp(path.stat().st_mtime, tz=UTC)
        content_type = mimetypes.guess_type(filename)[0] or "application/octet-stream"
        return _metadata(
            filename,
            content_type,
            data,
            created_at=modified,
            updated_at=modified,
        )

    async def create(self, filename: str, content_type: str, data: bytes) -> AvatarMetadata:
        def operation() -> AvatarMetadata:
            path = self._path(filename)
            if path.exists():
                raise AvatarAlreadyExistsError(filename)
            value = _metadata(filename, content_type, data)
            self._write_atomic(path, data)
            self._write_metadata(value)
            return value

        return await asyncio.to_thread(operation)

    async def list(self) -> list[AvatarMetadata]:
        def operation() -> list[AvatarMetadata]:
            values = []
            for path in sorted(self.root.iterdir(), key=lambda item: item.name.lower()):
                if not path.is_file() or path.suffix.lower() not in IMAGE_SUFFIXES:
                    continue
                data = path.read_bytes()
                values.append(self._read_metadata(path.name, data, path))
            return values

        return await asyncio.to_thread(operation)

    async def get(self, filename: str) -> StoredAvatar | None:
        def operation() -> StoredAvatar | None:
            path = self._path(filename)
            if not path.is_file():
                return None
            data = path.read_bytes()
            return StoredAvatar(self._read_metadata(filename, data, path), data)

        return await asyncio.to_thread(operation)

    async def update(self, filename: str, content_type: str, data: bytes) -> AvatarMetadata:
        def operation() -> AvatarMetadata:
            path = self._path(filename)
            if not path.is_file():
                raise AvatarNotFoundError(filename)
            existing_data = path.read_bytes()
            existing = self._read_metadata(filename, existing_data, path)
            value = _metadata(
                filename,
                content_type,
                data,
                created_at=existing.created_at,
                updated_at=_now(),
            )
            self._write_atomic(path, data)
            self._write_metadata(value)
            return value

        return await asyncio.to_thread(operation)

    async def delete(self, filename: str) -> None:
        def operation() -> None:
            path = self._path(filename)
            if not path.is_file():
                raise AvatarNotFoundError(filename)
            path.unlink()
            self._metadata_path(filename).unlink(missing_ok=True)

        await asyncio.to_thread(operation)


class MongoAvatarStore:
    """MongoDB-backed storage using PyMongo's native asyncio client."""

    def __init__(self, settings: Settings):
        self.client = AsyncMongoClient(
            settings.mongo_url,
            serverSelectionTimeoutMS=settings.mongo_timeout_ms,
        )
        self.collection = self.client[settings.mongo_database].avatars

    async def prepare(self) -> None:
        await self.collection.create_index("filename", unique=True)

    async def ping(self) -> bool:
        await self.client.admin.command("ping")
        return True

    async def close(self) -> None:
        await self.client.close()

    @staticmethod
    def _to_metadata(document: dict) -> AvatarMetadata:
        return AvatarMetadata.model_validate(
            {key: value for key, value in document.items() if key not in {"_id", "data"}}
        )

    async def create(self, filename: str, content_type: str, data: bytes) -> AvatarMetadata:
        value = _metadata(filename, content_type, data)
        document = value.model_dump()
        document.update({"_id": filename, "data": data})
        try:
            await self.collection.insert_one(document)
        except DuplicateKeyError as exc:
            raise AvatarAlreadyExistsError(filename) from exc
        return value

    async def list(self) -> list[AvatarMetadata]:
        values = []
        cursor = self.collection.find({}, {"data": 0}).sort("filename", 1)
        async for document in cursor:
            values.append(self._to_metadata(document))
        return values

    async def get(self, filename: str) -> StoredAvatar | None:
        document = await self.collection.find_one({"_id": filename})
        if document is None:
            return None
        return StoredAvatar(self._to_metadata(document), bytes(document["data"]))

    async def update(self, filename: str, content_type: str, data: bytes) -> AvatarMetadata:
        existing = await self.collection.find_one({"_id": filename}, {"created_at": 1})
        if existing is None:
            raise AvatarNotFoundError(filename)
        value = _metadata(
            filename,
            content_type,
            data,
            created_at=existing["created_at"],
            updated_at=_now(),
        )
        updated = await self.collection.find_one_and_update(
            {"_id": filename},
            {"$set": {**value.model_dump(), "data": data}},
            return_document=ReturnDocument.AFTER,
        )
        if updated is None:
            raise AvatarNotFoundError(filename)
        return self._to_metadata(updated)

    async def delete(self, filename: str) -> None:
        result = await self.collection.delete_one({"_id": filename})
        if result.deleted_count != 1:
            raise AvatarNotFoundError(filename)


def build_avatar_store(settings: Settings) -> AvatarStore:
    if settings.storage_backend == "mongodb":
        return MongoAvatarStore(settings)
    return FilesystemAvatarStore(settings.avatar_dir)
