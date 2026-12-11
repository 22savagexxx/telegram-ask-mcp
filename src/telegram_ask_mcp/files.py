"""Which local files the server is willing to send."""

from __future__ import annotations

from pathlib import Path

MAX_BYTES = 45 * 1024 * 1024  # Bot API accepts 50 MB; leave room for the multipart envelope.


class FileRefused(ValueError):
    pass


def resolve_sendable(raw: str, root: Path | None) -> Path:
    """Resolve `raw` to a file under `root`, or raise FileRefused.

    Sending a file moves it off the machine, so it is off unless a root is
    configured, and nothing outside that root can be sent. Symlinks are
    resolved first.
    """
    if root is None:
        raise FileRefused("file sending is disabled: set TELEGRAM_FILE_ROOT to allow it")
    root = root.resolve()
    candidate = Path(raw).expanduser()
    path = (candidate if candidate.is_absolute() else root / candidate).resolve()
    if root not in path.parents:
        raise FileRefused(f"{raw} is outside TELEGRAM_FILE_ROOT")
    if not path.is_file():
        raise FileRefused(f"{raw} is not a file")
    if path.stat().st_size > MAX_BYTES:
        raise FileRefused(f"{raw} is larger than {MAX_BYTES // (1024 * 1024)} MB")
    return path
