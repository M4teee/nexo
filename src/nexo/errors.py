"""Domain errors and stable CLI exit codes."""

class NexoError(Exception):
    """An expected, user-facing Nexo error."""

    exit_code = 2


class ValidationError(NexoError):
    exit_code = 2


class MissingPathError(ValidationError):
    """A safe relative target is absent."""


class ConflictError(NexoError):
    exit_code = 3


class RecoveryError(NexoError):
    exit_code = 4
