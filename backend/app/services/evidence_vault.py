import hashlib
import os
import shutil
import uuid
from pathlib import Path

from fastapi import HTTPException, UploadFile, status

from app.core.config import settings
from app.models.evidence import IntegrityResult

CHUNK_SIZE = 64 * 1024  # 64 KB bounded-memory streaming

VAULT_ROOT = Path(settings.EVIDENCE_VAULT_DIR).resolve()

ALLOWED_EVIDENCE_EXTENSIONS: dict[str, set[str]] = {
    ".csv": {"text/csv", "text/plain", "application/csv"},
    ".tsv": {"text/tab-separated-values", "text/plain"},
    ".txt": {"text/plain"},
    ".json": {"application/json", "text/plain"},
    ".eml": {"message/rfc822", "text/plain"},
    ".pdf": {"application/pdf"},
    ".png": {"image/png"},
    ".jpg": {"image/jpeg"},
    ".jpeg": {"image/jpeg"},
    ".xlsx": {"application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"},
    ".xls": {"application/vnd.ms-excel"},
}


def _detect_signature_mime(header: bytes, ext: str) -> str:
    """Validate file signature from actual bytes; never trust client-supplied MIME."""
    if header.startswith(b"MZ") or header.startswith(b"\x7fELF"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Executable files are strictly prohibited in the evidence vault.",
        )
    if ext == ".png":
        if header.startswith(b"\x89PNG\r\n\x1a\n"):
            return "image/png"
    elif ext in {".jpg", ".jpeg"}:
        if header.startswith(b"\xff\xd8\xff"):
            return "image/jpeg"
    elif ext == ".pdf":
        if header.startswith(b"%PDF-"):
            return "application/pdf"
    elif ext == ".xlsx":
        if header.startswith(b"PK\x03\x04"):
            return "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    elif ext == ".xls":
        if header.startswith(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"):
            return "application/vnd.ms-excel"
    elif ext in {".csv", ".tsv", ".txt", ".json", ".eml"}:
        if b"\x00" in header[:512]:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Text/structured evidence file contains disallowed binary null bytes.",
            )
        mapping = {
            ".csv": "text/csv",
            ".tsv": "text/tab-separated-values",
            ".txt": "text/plain",
            ".json": "application/json",
            ".eml": "message/rfc822",
        }
        return mapping[ext]

    raise HTTPException(
        status_code=status.HTTP_400_BAD_REQUEST,
        detail=f"File signature does not match declared extension '{ext}'.",
    )


async def ingest_evidence_file(case_id: uuid.UUID, file: UploadFile) -> dict:
    """Stream uploaded evidence to the vault, compute SHA-256, and mark original read-only."""
    raw_name = file.filename or "evidence"
    safe_original = Path(raw_name).name.strip()
    if not safe_original or ".." in safe_original or "/" in safe_original or "\\" in safe_original:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid filename.")

    ext = Path(safe_original).suffix.lower()
    if ext not in ALLOWED_EVIDENCE_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Extension '{ext or 'none'}' is not allowed in the evidence vault.",
        )

    max_bytes = settings.MAX_EVIDENCE_UPLOAD_MB * 1024 * 1024
    case_dir = (VAULT_ROOT / str(case_id)).resolve()
    if VAULT_ROOT.resolve() not in case_dir.parents:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid vault path.")
    case_dir.mkdir(parents=True, exist_ok=True)

    stored_filename = f"{uuid.uuid4().hex}{ext}"
    dest_path = (case_dir / stored_filename).resolve()
    if case_dir not in dest_path.parents or dest_path.exists():
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Unsafe destination path.")

    hasher = hashlib.sha256()
    total_bytes = 0
    header_bytes = b""
    detected_mime: str | None = None

    try:
        with dest_path.open("wb") as out:
            while True:
                chunk = await file.read(CHUNK_SIZE)
                if not chunk:
                    break
                if total_bytes == 0:
                    header_bytes = chunk[:512]
                    detected_mime = _detect_signature_mime(header_bytes, ext)
                total_bytes += len(chunk)
                if total_bytes > max_bytes:
                    raise HTTPException(
                        status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                        detail=f"Evidence file exceeds {settings.MAX_EVIDENCE_UPLOAD_MB} MB limit.",
                    )
                hasher.update(chunk)
                out.write(chunk)
    except HTTPException:
        dest_path.unlink(missing_ok=True)
        raise
    except Exception:
        dest_path.unlink(missing_ok=True)
        raise

    if total_bytes == 0 or detected_mime is None:
        dest_path.unlink(missing_ok=True)
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Uploaded file is empty.")

    try:
        os.chmod(dest_path, 0o444)
    except OSError:
        pass

    return {
        "original_filename": safe_original,
        "stored_filename": stored_filename,
        "storage_rel_path": f"{case_id}/{stored_filename}",
        "declared_mime_type": (file.content_type or "application/octet-stream")[:120],
        "detected_mime_type": detected_mime,
        "file_size_bytes": total_bytes,
        "original_sha256": hasher.hexdigest(),
    }


def resolve_vault_file(storage_rel_path: str) -> Path:
    """Safely resolve a stored vault relative path without exposing it externally."""
    target = (VAULT_ROOT / storage_rel_path).resolve()
    if VAULT_ROOT.resolve() not in target.parents:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid vault reference.")
    return target


def verify_vault_file_sha256(storage_rel_path: str, expected_sha256: str) -> tuple[IntegrityResult, str | None]:
    """Recompute SHA-256 of the stored original without modifying it."""
    target = resolve_vault_file(storage_rel_path)
    hasher = hashlib.sha256()
    try:
        if not target.is_file():
            return IntegrityResult.MISSING_FILE, None
        with target.open("rb") as f:
            while True:
                chunk = f.read(CHUNK_SIZE)
                if not chunk:
                    break
                hasher.update(chunk)
    except OSError:
        # Distinguish an unavailable read from a hash mismatch. The attempt is
        # still persisted by the API, with no computed digest.
        return IntegrityResult.MISSING_FILE, None
    computed = hasher.hexdigest()
    if computed == expected_sha256:
        return IntegrityResult.VERIFIED, computed
    return IntegrityResult.INTEGRITY_MISMATCH, computed


def create_working_copy_file(storage_rel_path: str, case_id: uuid.UUID, original_filename: str) -> dict:
    """Create a separate working copy from the original without altering the original."""
    src = resolve_vault_file(storage_rel_path)
    if not src.exists() or not src.is_file():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Original evidence file is missing from vault; cannot create working copy.",
        )

    ext = Path(original_filename).suffix.lower()
    wc_dir = (VAULT_ROOT / str(case_id) / "working_copies").resolve()
    if VAULT_ROOT.resolve() not in wc_dir.parents:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid working copy path.")
    wc_dir.mkdir(parents=True, exist_ok=True)

    stored_filename = f"wc_{uuid.uuid4().hex}{ext}"
    dest = (wc_dir / stored_filename).resolve()
    shutil.copyfile(src, dest)

    hasher = hashlib.sha256()
    with dest.open("rb") as f:
        while True:
            chunk = f.read(CHUNK_SIZE)
            if not chunk:
                break
            hasher.update(chunk)

    return {
        "stored_filename": stored_filename,
        "storage_rel_path": f"{case_id}/working_copies/{stored_filename}",
        "working_sha256": hasher.hexdigest(),
    }
