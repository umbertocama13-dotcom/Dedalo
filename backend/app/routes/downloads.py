"""Download responses shared by the routes that export CSV files."""

from fastapi import Response

CSV_RESPONSES = {200: {"content": {"text/csv": {}}, "description": "CSV file, UTF-8 with BOM, semicolon separated"}}


def csv_download(content: bytes, filename: str) -> Response:
    """Wraps CSV bytes in a response that makes the browser save the file.

    Args:
        content: File content.
        filename: Name proposed to the browser.

    Returns:
        The response.
    """
    return Response(
        content=content,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
