class TeamsScraperError(Exception):
    """A failed run with a stable code. The message follows the language; the code does not."""

    def __init__(self, code, message, cause=None):
        super().__init__(message)
        self.code = code
        if cause is not None:
            self.__cause__ = cause
