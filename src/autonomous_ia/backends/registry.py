"""Choose a backend by capability and probe result."""
from __future__ import annotations

from .base import Backend, BackendError, Capability


def usable(backends: list[Backend], required: set[Capability]):
    """Return (usable backends, rejection reasons)."""
    ok, reasons = [], []
    for backend in backends:
        missing = required - backend.capabilities
        if missing:
            names = ", ".join(sorted(cap.value for cap in missing))
            reasons.append(f"{backend.name}: missing capability {names}")
            continue
        probe = backend.probe()
        if probe.ok:
            ok.append(backend)
        else:
            reasons.append(f"{backend.name}: {probe.reason}")
    return ok, reasons


def select(backends: list[Backend], required: set[Capability]) -> Backend:
    """Return the first backend that can do the work. Raise otherwise."""
    ok, reasons = usable(backends, required)
    if not ok:
        raise BackendError(
            "no backend can do this: " + ("; ".join(reasons) if reasons else "no backend given")
        )
    return ok[0]
