"""Outcome of the import of a registry or problems CSV file, both for the preview and for the real import."""

from pydantic import BaseModel


class ImportIssue(BaseModel):
    """A problem (error) or a change to confirm (warning) in a file; the message is in Italian for the expert."""

    line: int
    column: str | None
    message: str


class CsvImportReport(BaseModel):
    """What the file would change (preview) or changed (``applied`` True).

    Errors block the whole file. Warnings never block it: they show what the expert is about
    to change (registry) or what looks like a duplicate (problems).
    """

    applied: bool
    to_create: int
    to_update: int
    unchanged: int
    errors: list[ImportIssue]
    warnings: list[ImportIssue]
