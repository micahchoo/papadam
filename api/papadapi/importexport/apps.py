from django.apps import AppConfig


class ImportexportConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "papadapi.importexport"

    def ready(self) -> None:
        import papadapi.importexport.signals  # noqa: F401
