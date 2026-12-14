"""HTTP helpers."""

from fastapi.responses import JSONResponse


class UTF8JSONResponse(JSONResponse):
    """JSON response declaring its charset explicitly.

    Some clients (notably Windows PowerShell 5.1) otherwise decode Arabic and
    accented French text with a legacy code page.
    """

    media_type = "application/json; charset=utf-8"
