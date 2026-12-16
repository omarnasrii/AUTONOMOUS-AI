"""Typed errors so library code can raise and the CLI can map to exit codes."""


class ToolError(RuntimeError):
    """A system tool is missing or fails."""


class CaptureError(RuntimeError):
    """A screenshot could not be taken or saved."""


class PointerError(RuntimeError):
    """The pointer could not reach a target."""


class ValidationError(RuntimeError):
    """A figure failed validation or could not be validated."""


class StopError(RuntimeError):
    """The run was stopped by the user or the stop file."""
