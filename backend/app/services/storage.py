import hashlib
import os
import socket
import struct
import uuid
from pathlib import Path

from fastapi import HTTPException, UploadFile

from app.core.config import get_settings


def _recv_exact(client: socket.socket, size: int) -> bytes:
    chunks = bytearray()
    while len(chunks) < size:
        part = client.recv(size - len(chunks))
        if not part:
            raise RuntimeError("ClamAV closed the connection during scanning")
        chunks.extend(part)
    return bytes(chunks)


def scan_with_clamav(path: Path) -> None:
    settings = get_settings()
    if not settings.clamav_host:
        if settings.clamav_required:
            raise HTTPException(status_code=503, detail="Malware scanning is required but not configured")
        return
    try:
        with socket.create_connection((settings.clamav_host, settings.clamav_port), timeout=15) as client:
            client.settimeout(30)
            client.sendall(b"zINSTREAM" + bytes([0]))
            with path.open("rb") as source:
                while chunk := source.read(1024 * 1024):
                    client.sendall(struct.pack("!I", len(chunk)))
                    client.sendall(chunk)
            client.sendall(struct.pack("!I", 0))
            response = bytearray()
            while not response.endswith(bytes([0])) and len(response) < 4096:
                part = client.recv(1024)
                if not part:
                    break
                response.extend(part)
        result = bytes(response).decode("utf-8", errors="replace").strip(chr(0))
        if result.endswith("FOUND"):
            raise HTTPException(status_code=422, detail="The uploaded PDF was flagged by malware scanning")
        if not result.endswith("OK"):
            raise RuntimeError("ClamAV returned an invalid scan response")
    except HTTPException:
        raise
    except (OSError, TimeoutError, RuntimeError) as exc:
        if settings.clamav_required:
            raise HTTPException(status_code=503, detail="Malware scanning is unavailable; upload rejected") from exc
        raise HTTPException(status_code=503, detail="Configured malware scanner is unavailable") from exc


async def store_pdf(upload: UploadFile) -> tuple[str, Path, int, str]:
    settings = get_settings()
    root = settings.storage_root.resolve()
    root.mkdir(parents=True, exist_ok=True)
    stored_name = f"{uuid.uuid4().hex}.pdf"
    destination = root / stored_name
    temporary = root / f".{stored_name}.part"
    digest = hashlib.sha256()
    size = 0
    header = b""

    try:
        with temporary.open("xb") as target:
            while chunk := await upload.read(1024 * 1024):
                if not header:
                    header = chunk[:5]
                size += len(chunk)
                if size > settings.max_upload_bytes:
                    raise HTTPException(status_code=413, detail="PDF exceeds the upload size limit")
                if size > 5 and header != b"%PDF-":
                    raise HTTPException(status_code=415, detail="File is not a valid PDF")
                digest.update(chunk)
                target.write(chunk)

        if size == 0 or header != b"%PDF-":
            raise HTTPException(status_code=415, detail="File is not a valid PDF")
        scan_with_clamav(temporary)
        os.replace(temporary, destination)
        return stored_name, destination, size, digest.hexdigest()
    except Exception:
        temporary.unlink(missing_ok=True)
        destination.unlink(missing_ok=True)
        raise
    finally:
        await upload.close()


def delete_stored_file(path: str) -> None:
    candidate = Path(path).resolve()
    root = get_settings().storage_root.resolve()
    if candidate.parent != root:
        raise ValueError("Refusing to delete a file outside the storage root")
    candidate.unlink(missing_ok=True)
