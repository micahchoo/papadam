"""Lines of the server log without the secrets that some addresses hold.

A link to a file, for a guest or to the numbers is a key: who can read it can
use it. So a line shows the shape of an address and only the numbers and UUIDs
in it. Those name a record and open nothing. Every other open place is hidden,
also in an address that somebody adds later. Never use a UUID as a secret.
"""

from __future__ import annotations

import logging
import re
from typing import TYPE_CHECKING, Any
from urllib.parse import unquote, urlsplit

from django.core.handlers.wsgi import get_path_info
from django.urls import Resolver404, resolve
from gunicorn.glogging import Logger

if TYPE_CHECKING:
    from datetime import timedelta

_NAMES_A_RECORD = re.compile(r"\d+|[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}", re.I)
_UNKNOWN = "<no such address>"


def safe_address(path: str) -> str:
    """The path with <token> and the like in place of what could be a secret."""
    match = None
    # Without its last / an address leads to a redirect, but holds the same secret
    for asked in (path, f"{path}/"):
        try:
            match = resolve(asked)
            break
        except Resolver404:
            continue
    if match is None:
        return _UNKNOWN
    places = [*match.kwargs.items(), *(("value", v) for v in match.args)]
    hidden = {
        str(value): f"<{name}>"
        for name, value in places
        if value and not _NAMES_A_RECORD.fullmatch(str(value))
    }
    # The longest first: a short value can be a part of a long one
    for value in sorted(hidden, key=len, reverse=True):
        path = path.replace(value, hidden[value])
    return path


class AccessLog(Logger):
    """For gunicorn: startup.sh names this class."""

    def access(
        self, resp: Any, req: Any, environ: dict[str, Any], request_time: timedelta
    ) -> None:
        # Docker asks each 30 seconds. Only a bad answer is news.
        healthy = str(resp.status).startswith("200")
        if healthy and environ.get("PATH_INFO") == "/healthcheck/":
            return
        super().access(resp, req, environ, request_time)

    def atoms(
        self, resp: Any, req: Any, environ: dict[str, Any], request_time: timedelta
    ) -> dict[str, Any]:
        atoms: dict[str, Any] = super().atoms(resp, req, environ, request_time)
        path = safe_address(get_path_info(environ))
        method, protocol = atoms["m"], atoms["H"]
        # The query can hold a token or the words of a search; the referer is an
        # address of the app, such as /guest/<token>
        line = f"{method} {path} {protocol}"
        return atoms | {"r": line, "U": path, "q": "", "f": "-"}

    def exception(self, msg: str, *args: Any, **kwargs: Any) -> None:
        # gunicorn names the address when the app breaks before the first byte
        if msg.startswith("Error handling request") and args:
            *others, uri = args
            args = (*others, safe_address(unquote(urlsplit(str(uri)).path)))
        super().exception(msg, *args, **kwargs)


class SafeAddresses(logging.Filter):
    """For Django, which writes the address of each request that it refuses."""

    def filter(self, record: logging.LogRecord) -> bool:
        path = getattr(getattr(record, "request", None), "path", None)
        if path and isinstance(record.args, tuple):
            record.args = tuple(
                safe_address(path) if arg == path else arg for arg in record.args
            )
        return True
