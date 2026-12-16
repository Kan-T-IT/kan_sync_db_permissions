"""Signal handlers for synchronizing user and group permissions with PostgreSQL roles."""

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.contrib.auth.signals import user_logged_in
from django.db.models.signals import m2m_changed
from django.dispatch import receiver
from geonode.groups.models import GroupProfile

from .database import add_role_to_user, create_role, remove_role_from_user
from .messages import log_debug

User = get_user_model()

CONTRIBUTORS_ROLE = settings.SYNC_POSTGRES_CONTRIBUTORS_ROLE
LOGGER_ROLE = settings.SYNC_DDL_LOGGER_ROLE


@receiver(user_logged_in)
def ensure_user_role(sender, user, request, **kwargs):
    """When a user logs in, create the role in PostgreSQL if it does not exist."""

    rolename = user.username

    log_debug(f'User {rolename} logged in, attempting to create the database role...')
    create_role(rolename=rolename, is_user=True)
    add_role_to_user(rolename, LOGGER_ROLE)


@receiver(m2m_changed, sender=User.groups.through)
def user_group_changed(sender, instance, action, reverse, model, pk_set, **kwargs):
    """
    Detect when a user is assigned to or removed from a group.
    """

    contributor_group = 'contributors'

    # We only care about synchronizing groups linked to a GeoNode GroupProfile,
    # or the specific 'contributors' group that maps to a database role.
    modified_groups = Group.objects.filter(pk__in=pk_set)
    groups_to_sync = set()

    # Filter groups that should be synchronized (those with an associated GroupProfile or the 'contributors' group)
    for group in modified_groups:
        if GroupProfile.objects.filter(group_id=group.pk).exists() or group.name == contributor_group:
            groups_to_sync.add(group)

    if not groups_to_sync:
        return

    if groups_to_sync and action in ['post_add', 'post_remove']:
        log_debug(
            f'Groups {", ".join([str(g) for g in groups_to_sync])} have been modified for user {instance.username}.'
        )

    for group in groups_to_sync:
        rolename = CONTRIBUTORS_ROLE if group.name == contributor_group else group.name
        if action == 'post_add':
            create_role(rolename=rolename, is_user=False)
            add_role_to_user(username=instance.username, rolename=rolename)
            log_debug(f'User {instance.username} has been added to group {rolename}.')
        elif action == 'post_remove':
            remove_role_from_user(username=instance.username, rolename=rolename)
            log_debug(f'User {instance.username} has been removed from group {rolename}.')
