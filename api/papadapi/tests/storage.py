from django.core.files.storage import InMemoryStorage

from papadapi.common.storage import LinkedStorage


class InMemoryLinkedStorage(LinkedStorage, InMemoryStorage):
    """The app's link behaviour over files kept in memory."""
