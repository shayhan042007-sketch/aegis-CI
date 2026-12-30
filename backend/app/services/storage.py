import hashlib
import os
import uuid
from pathlib import Path
from fastapi import HTTPException, UploadFile, status
from app.core.config import settings

MAX_ATTACHMENT_BYTES = 10 * 1024 * 1024  # 10 MB

ALLOWED_EXTENSIONS: dict[str, set[str]] = {
    ".png": {"image/png"},
    ".jpg": {"image/jpeg"},
    ".jpeg": {"image/jpeg"},
    ".pdf": {"application/pdf"},
    ".txt": {"text/plain"},
    ".csv": {"text/csv", "text/plain", "application/csv"},
    ".eml": {"message/rfc822", "text/plain"},
}

STORAGE_ROOT = Path(settings.COMPLAINT_ATTACHMENTS_DIR).resolve()


def _detect_mime_from_bytes(header: bytes, ext: str) -> str:
    """Inspect magic bytes instead of trusting client-supplied MIME types."""
    if header.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if header.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if header.startswith(b"%PDF-"):
        return "application/pdf"
    if ext in {".txt", ".csv", ".eml"}:
        # Reject binary/executable headers disguised as text
        if b"\x00" in header[:512] or header.startswith(b"MZ") or header.startswith(b"\x7fELF"):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Uploaded text/CSV file contains disallowed binary content.",
            )
        return "text/csv" if ext == ".csv" else ("message/rfc822" if ext == ".eml" else "text/plain")
    raise HTTPException(
        status_code=status.HTTP_400_BAD_REQUEST,
        detail="File signature does not match an allowed document or image type.",
    )


async def save_complaint_attachment(complaint_id: uuid.UUID, file: UploadFile) -> dict:
    """Validate, hash, and store a complaint attachment outside the public frontend directory."""
    raw_name = file.filename or "attachment"
    safe_original = Path(raw_name).name.strip()
    if not safe_original or ".." in safe_original or "/" in safe_original or "\\" in safe_original:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid filename.",
        )

    ext = Path(safe_original).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"File extension '{ext or 'none'}' is not permitted. Allowed: {', '.join(sorted(ALLOWED_EXTENSIONS))}.",
        )

    content = await file.read()
    size = len(content)
    if size == 0:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Uploaded file is empty.")
    if size > MAX_ATTACHMENT_BYTES:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail="File exceeds the 10 MB size limit.",
        )

    detected_mime = _detect_mime_from_bytes(content[:512], ext)
    if detected_mime not in ALLOWED_EXTENSIONS[ext]:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="File contents do not match the declared file extension.",
        )

    sha256_hash = hashlib.sha256(content).hexdigest()
    stored_filename = f"{uuid.uuid4().hex}{ext}"

    complaint_dir = (STORAGE_ROOT / str(complaint_id)).resolve()
    if STORAGE_ROOT.resolve() not in complaint_dir.parents:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid storage path.")
    complaint_dir.mkdir(parents=True, exist_ok=True)

    dest_path = (complaint_dir / stored_filename).resolve()
    if complaint_dir not in dest_path.parents:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Path traversal blocked.")

    dest_path.write_bytes(content)
    try:
        os.chmod(dest_path, 0o444)
    except OSError:
        pass

    return {
        "original_filename": safe_original,
        "stored_filename": stored_filename,
        "storage_rel_path": f"complaint_attachments/{complaint_id}/{stored_filename}",
        "declared_mime_type": (file.content_type or "application/octet-stream")[:120],
        "detected_mime_type": detected_mime,
        "file_size_bytes": size,
        "sha256_hash": sha256_hash,
    }
