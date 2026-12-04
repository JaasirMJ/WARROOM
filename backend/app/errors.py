"""API error raised by the service layer and mapped to ErrorResponse by main.py."""
from __future__ import annotations

from typing import Optional


class ApiError(Exception):
    def __init__(self, status: int, message: str, details: Optional[list] = None):
        super().__init__(message)
        self.status = status
        self.message = message
        self.details = details
