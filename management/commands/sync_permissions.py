"""Django management command to force synchronization of permissions, groups, and users. This is useful when installing this add-on in environments with pre-existing layers.

Usage example:

    python manage.py sync_permissions

"""

from django.core.management.base import BaseCommand
from geonode.modules.kan_sync_db_permissions.sync_permissions import sync_all


class Command(BaseCommand):
    """Django management command to synchronize permissions, groups, and users without relying on signals."""

    help = 'Synchronize permissions, groups, and users without relying on signals.'

    def handle(self, *args, **kwargs):
        """Handle the command execution."""

        sync_all()
        self.stdout.write(self.style.SUCCESS('Sync completed!'))
