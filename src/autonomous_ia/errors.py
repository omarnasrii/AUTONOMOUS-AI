"""Shared error type for the report commands."""


class ToolError(RuntimeError):
    """Raised when an external tool is missing or fails."""
