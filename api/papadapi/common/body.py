"""What a request brings: always fields, never a bare list or word."""

from typing import IO, TYPE_CHECKING, Any, cast

from rest_framework.exceptions import ParseError
from rest_framework.parsers import JSONParser

if TYPE_CHECKING:
    from collections.abc import Mapping

    from rest_framework.request import Request


class FieldsParser(JSONParser):
    """JSON where every view may ask for a field by its name."""

    def parse(
        self,
        stream: IO[bytes],
        media_type: str | None = None,
        parser_context: "Mapping[str, Any] | None" = None,
    ) -> dict[str, Any]:
        sent = super().parse(stream, media_type, parser_context)
        if not isinstance(sent, dict):
            raise ParseError("Send fields with names.")
        return sent


def fields_of(request: "Request") -> dict[str, Any]:
    """The fields of the request, for the type checker; the parser made sure of them."""
    return cast("dict[str, Any]", request.data)
