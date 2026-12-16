import fcntl

import pytest

from autonomous_ia import lock
from autonomous_ia.lock import DesktopBusy, desktop_lock


def test_lock_blocks_a_second_holder(tmp_path, monkeypatch):
    monkeypatch.setenv("AUTONOMOUS_IA_STATE_DIR", str(tmp_path))
    monkeypatch.delenv("AUTONOMOUS_IA_LOCK_HELD", raising=False)
    path = lock.lock_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    handle = open(path, "w", encoding="utf-8")  # noqa: SIM115 - held for the lock test
    fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    try:
        with pytest.raises(DesktopBusy, match="busy"), desktop_lock("second"):
            pass
    finally:
        handle.close()


def test_lock_is_reentrant_inside_the_process(tmp_path, monkeypatch):
    monkeypatch.setenv("AUTONOMOUS_IA_STATE_DIR", str(tmp_path))
    monkeypatch.delenv("AUTONOMOUS_IA_LOCK_HELD", raising=False)
    with desktop_lock("outer"), desktop_lock("inner"):
        pass
