import hashlib
import os
import re
import subprocess
import sys
import unicodedata
from pathlib import Path
from urllib.parse import unquote

from fastapi import HTTPException


def filename(raw: str) -> str:
    try:
        name = unicodedata.normalize("NFKC", unquote(raw, errors="strict"))
    except UnicodeError as exc:
        raise HTTPException(422, "Invalid filename") from exc
    if (
        not 5 <= len(name) <= 120
        or not name.isprintable()
        or name.strip() != name
        or name.startswith(".")
        or ".." in name
        or re.search(r'[<>:"/\\|?*%]', name)
        or name.split(".")[0].rstrip().upper()
        in {"CON", "PRN", "AUX", "NUL", *(f"{s}{i}" for s in ("COM", "LPT") for i in range(10))}
    ):
        raise HTTPException(422, "Use a plain filename without paths or special characters")
    if not name.lower().endswith(".pdf"):
        raise HTTPException(415, "Choose a PDF file")
    return name


def analyse(data, settings):
    if not data.startswith(b"%PDF-") or not data.rstrip().endswith(b"%%EOF"):
        raise HTTPException(422, "Choose a complete, readable PDF")
    try:
        result = subprocess.run(
            [
                # Target the Windows interpreter itself so a timeout kills the parser.
                sys._base_executable if os.name == "nt" else sys.executable,
                "-I",
                str(Path(__file__).with_name("pdf_probe.py")),
                str(settings.max_pages),
                str(Path(sys.prefix) / "Lib" / "site-packages"),
            ],
            input=data,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            timeout=settings.parse_seconds,
            check=False,
            creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
        )
    except subprocess.TimeoutExpired as exc:
        raise HTTPException(422, "PDF inspection took too long") from exc
    if result.returncode or not result.stdout.strip().lstrip(b"-").isdigit():
        raise HTTPException(422, "PDF inspection exceeded available resources")
    count = int(result.stdout)
    if not 1 <= count <= settings.max_pages:
        reason = {
            -1: "Unlock the PDF before uploading",
            -2: f"Upload a PDF with 1 to {settings.max_pages} pages",
            -3: "PDF page dimensions exceed the supported limits",
        }
        raise HTTPException(422, reason.get(count, "PDF is damaged or unsupported"))
    return count


class Storage:
    def __init__(self, settings):
        # Each database gets its own file namespace, including disposable tests.
        self.root = settings.database_path.with_name(settings.database_path.name + ".files")
        self.budget = settings.storage_bytes

    def path(self, key, area="uploads"):
        if not re.fullmatch("[0-9a-f]{32}", key) or area not in {"uploads", "temp", "outputs"}:
            raise ValueError("Invalid storage reference")
        folder = self.root / area
        path = folder / key
        if path.resolve() != path or path.is_symlink():
            raise OSError("Invalid storage location")
        return path

    def save(self, key, data, area="uploads"):
        temp = self.path(key, "temp")
        final = self.path(key, area)
        for directory in ("temp", "uploads", "outputs"):
            folder = self.root / directory
            if folder.resolve() != folder:
                raise OSError("Unsafe storage directory")
            folder.mkdir(parents=True, exist_ok=True)
        used = sum(p.stat().st_size for p in self.root.glob("*/*") if p.is_file())
        if used + len(data) > self.budget:
            raise HTTPException(507, "Temporary storage is full")
        if final.exists():
            raise OSError("Storage collision")
        stream = temp.open("xb")
        try:
            with stream:
                stream.write(data)
                stream.flush()
                os.fsync(stream.fileno())
            if area == "outputs":
                os.link(temp, final)
            else:
                temp.replace(final)
        finally:
            self.remove(key, "temp")

    def verify(self, draft):
        path = self.path(draft.storage_key)
        if not path.is_file() or path.stat().st_size != draft.file_size_bytes:
            raise HTTPException(409, "Document unavailable. Upload again.")
        with path.open("rb") as source:
            if hashlib.file_digest(source, "sha256").hexdigest() != draft.checksum:
                raise HTTPException(409, "Document changed. Upload again.")

    def remove(self, key, area="uploads"):
        try:
            self.path(key, area).unlink(missing_ok=True)
            return True
        except (ValueError, OSError):
            return False
