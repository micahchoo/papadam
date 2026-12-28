"""How a request is read. The tests have their own settings, and must read it the same."""

PARSERS = (
    "papadapi.common.body.FieldsParser",
    "rest_framework.parsers.FormParser",
    "rest_framework.parsers.MultiPartParser",
)
