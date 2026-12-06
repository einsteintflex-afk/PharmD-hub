"""Private file storage on local disk (swap for S3-compatible storage by changing this module)."""
import hashlib
import os
import uuid
from pathlib import Path
from fastapi import HTTPException, UploadFile
from ..config import get_settings


def root() -> Path:
    p = Path(get_settings().storage_dir).resolve()
    p.mkdir(parents=True, exist_ok=True)
    return p


def save_bytes(data: bytes, suffix: str = "") -> tuple[str, str]:
    key = uuid.uuid4().hex + suffix
    (root() / key).write_bytes(data)
    return key, hashlib.sha256(data).hexdigest()


def read_bytes(key: str) -> bytes:
    path = (root() / key).resolve()
    if root() not in path.parents:  # path traversal guard
        raise HTTPException(400, "Invalid file key")
    if not path.exists():
        raise HTTPException(404, "File missing from storage")
    return path.read_bytes()


def delete(key: str):
    path = (root() / key).resolve()
    if root() in path.parents and path.exists():
        os.remove(path)


IMAGE_MAGIC = {b"\x89PNG\r\n\x1a\n": "image/png", b"\xff\xd8\xff": "image/jpeg", b"RIFF": "image/webp"}


async def read_upload(file: UploadFile, kinds: tuple[str, ...]) -> tuple[bytes, str]:
    """Read an upload with size cap and magic-byte validation. Returns (data, content_type)."""
    limit = get_settings().max_upload_mb * 1024 * 1024
    data = await file.read(limit + 1)
    if len(data) > limit:
        raise HTTPException(413, f"File exceeds {get_settings().max_upload_mb} MB limit")
    if not data:
        raise HTTPException(400, "Empty file")
    if "pdf" in kinds and data[:5] == b"%PDF-":
        return data, "application/pdf"
    if "image" in kinds:
        for magic, ct in IMAGE_MAGIC.items():
            if data.startswith(magic) and (ct != "image/webp" or data[8:12] == b"WEBP"):
                return data, ct
    raise HTTPException(415, "Unsupported or invalid file type")
