import re
from pathlib import Path

from app.core.config import settings


_STORAGE_KEY_PATTERN = re.compile(r"^[a-f0-9]{32}$")


def get_attachment_path(storage_key: str) -> Path:
    if not _STORAGE_KEY_PATTERN.fullmatch(storage_key):
        raise ValueError("Invalid attachment storage key")

    storage_root = settings.ATTACHMENT_STORAGE_PATH
    if not storage_root.is_absolute():
        storage_root = Path(__file__).resolve().parents[2] / storage_root
    return storage_root / storage_key


def save_attachment(storage_key: str, content: bytes) -> Path:
    path = get_attachment_path(storage_key)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("xb") as attachment_file:
        attachment_file.write(content)
    return path


def remove_attachment(storage_key: str) -> None:
    get_attachment_path(storage_key).unlink(missing_ok=True)
