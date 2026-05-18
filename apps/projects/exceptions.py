class ProjectOperationError(Exception):
    """Base error para operaciones de proyecto."""


class ProjectArchiveError(ProjectOperationError):
    """Error de archivado de proyecto."""


class ProjectRestoreError(ProjectOperationError):
    """Error de restauración de proyecto."""


class ProjectCodeConflictError(ProjectRestoreError):
    """El código del proyecto ya existe y no puede reutilizarse."""
