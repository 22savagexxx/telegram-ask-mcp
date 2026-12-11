import pytest

from telegram_ask_mcp import files
from telegram_ask_mcp.files import FileRefused, resolve_sendable


@pytest.fixture
def root(tmp_path):
    base = tmp_path / "out"
    base.mkdir()
    (base / "report.md").write_text("# report")
    return base


def test_sending_is_off_until_a_root_is_configured():
    with pytest.raises(FileRefused, match="disabled"):
        resolve_sendable("report.md", None)


def test_files_under_the_root_resolve_relative_or_absolute(root):
    assert resolve_sendable("report.md", root) == (root / "report.md").resolve()
    assert resolve_sendable(str(root / "report.md"), root) == (root / "report.md").resolve()


@pytest.mark.parametrize("raw", ["../secret.txt", "/etc/hosts", "~/.ssh/id_ed25519"])
def test_paths_outside_the_root_are_refused(root, raw):
    (root.parent / "secret.txt").write_text("x")
    with pytest.raises(FileRefused, match="outside"):
        resolve_sendable(raw, root)


def test_a_symlink_out_of_the_root_is_refused(root):
    outside = root.parent / "secret.txt"
    outside.write_text("x")
    (root / "innocent.txt").symlink_to(outside)
    with pytest.raises(FileRefused, match="outside"):
        resolve_sendable("innocent.txt", root)


def test_directories_missing_files_and_oversized_files_are_refused(root, monkeypatch):
    (root / "dir").mkdir()
    with pytest.raises(FileRefused, match="not a file"):
        resolve_sendable("dir", root)
    with pytest.raises(FileRefused, match="not a file"):
        resolve_sendable("missing.md", root)
    monkeypatch.setattr(files, "MAX_BYTES", 3)
    with pytest.raises(FileRefused, match="larger than"):
        resolve_sendable("report.md", root)
