"""Custom logging functions for the kan_sync_db_permissions module."""

import os
from datetime import datetime

from django.conf import settings

LOG_FILE = os.path.join(settings.PROJECT_ROOT, 'modules', 'kan_sync_db_permissions', 'kan_sync_db_permissions.log')


def log_to_file(message):
    """Log a message to the custom log file."""

    with open(LOG_FILE, 'a', encoding='utf-8') as f:
        f.write(f'{datetime.now()}: {message}\n')


log_to_file('--- Starting new log entry ---')
