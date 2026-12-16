"""This file is used to configure the app."""

from django.apps import AppConfig


class SyncDbPermissions(AppConfig):
    """This class is used to configure the app."""

    name = 'geonode.modules.kan_sync_db_permissions'

    def ready(self):
        """This method is called when the app is ready."""

        from . import database, receivers, signals  # noqa: F401

        database.setup_database_requirements()
