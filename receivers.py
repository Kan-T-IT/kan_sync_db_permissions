"""This module contains the receivers for the signals of the models."""

from django.conf import settings
from django.contrib.auth import get_user_model
from django.db.models.signals import post_delete, post_save
from django.dispatch import receiver
from geonode.groups.models import GroupMember, GroupProfile
from guardian.models import GroupObjectPermission, UserObjectPermission

from .helper import (
    delete_group,
    delete_permission,
    delete_user,
    set_group_member,
    set_permission,
    unset_group_member,
)
from .messages import log_debug

excluded_roles = getattr(settings, 'SYNC_DB_PERMISSIONS_BLACKLIST', [])

User = get_user_model()


def get_user_name(instance) -> str:
    """Get the username from the instance."""

    user = getattr(instance, 'user', None)
    return user.username if user else ''


def get_group_name(instance) -> str:
    """Get the group name from the instance."""

    group = getattr(instance, 'group', None)
    return group.name if group else ''


def get_group_profile_name(instance) -> str:
    """Get the group profile name from the instance."""

    group_profile = getattr(instance, 'group', None)
    return group_profile.slug if group_profile else ''


def check_rolename(rolename: str, groupname: str) -> str:
    """Check if the rolename is in the excluded roles list."""

    rolename = rolename.lower()
    groupname = groupname.lower()

    role_ok = True
    if rolename:
        role_ok = rolename not in excluded_roles and not rolename.startswith('pg_')

    group_ok = True
    if groupname:
        group_ok = groupname not in excluded_roles and not groupname.startswith('pg_')

    return role_ok and group_ok


# - User -


# @receiver(post_delete, sender=GroupProfile)
@receiver(post_delete, sender=User)
def user_deleted(sender, instance, **kwargs):
    """Signal receiver when a user is deleted."""

    username = getattr(instance, 'username', '')

    if check_rolename(rolename=username, groupname=''):
        log_debug(f'Trying to delete user -> username: {username}.')
        result = delete_user(username)
        if result:
            log_debug(f'User successfully deleted! -> username: {username}')


# - UserObjectPermission / GroupObjectPermission -


@receiver(post_save, sender=UserObjectPermission)
@receiver(post_save, sender=GroupObjectPermission)
def object_permission_change(sender, instance, created, **kwargs):
    """Signal receiver when a permission is granted."""

    username = get_user_name(instance)
    groupname = get_group_name(instance)
    if not check_rolename(rolename=username, groupname=groupname):
        message = ''
        if username:
            message = f'Username "{username}"'

        if groupname:
            message += f'{" or " if username else ""}Groupname "{groupname}"'

        log_debug(f'{message} is in the excluded roles list.')
        return

    content_type = instance.content_type.model
    if content_type not in ['dataset', 'resourcebase']:
        log_debug(f'Content type {content_type} is not supported for permission handling.')
        return

    permission = instance.permission.codename
    permission_type = permission.split('_')[0].lower()  # 'view', 'change', 'delete', etc.
    if permission_type not in ['view', 'change', 'delete', 'download']:
        log_debug(f'Permission type {permission_type} is not supported.')
        return

    dataset_name = instance.content_object.alternate or ''
    if ':' in dataset_name:
        dataset_name = dataset_name.split(':')[1]

    if not dataset_name:
        log_debug('Dataset name is not found.')
        return

    log_debug(
        f'Trying to grant permission -> user: {username} group: {groupname} dataset: {dataset_name} permission: {permission}'
    )
    result = set_permission(username, groupname, dataset_name, permission)  # permission_data)
    if result:
        log_debug(f'Permission successfully granted! -> user: {username} group: {groupname} dataset: {dataset_name}')


@receiver(post_delete, sender=UserObjectPermission)
@receiver(post_delete, sender=GroupObjectPermission)
def object_permission_deletion(sender, instance, **kwargs):
    """Signal receiver when a permission is revoked."""

    username = get_user_name(instance)
    groupname = get_group_name(instance)

    dataset_name = instance.content_object.alternate or ''
    if ':' in dataset_name:
        dataset_name = dataset_name.split(':')[1]

    if not dataset_name:
        log_debug('Dataset name is not found.')
        return

    permission = instance.permission.codename
    if check_rolename(rolename=username, groupname=groupname) and (
        'dataset' in permission or 'resourcebase' in permission
    ):
        log_debug(f'Trying to revoke permission -> user: {username} group: {groupname} dataset: {dataset_name}.')
        result = delete_permission(username, groupname, dataset_name)
        if result:
            log_debug(
                f'Permission successfully revoked! -> user: {username} group: {groupname} dataset: {dataset_name}'
            )


# - GroupProfile -


@receiver(post_delete, sender=GroupProfile)
def group_profile_deleted(sender, instance, **kwargs):
    """Signal receiver when a group is deleted."""

    groupname = getattr(instance, 'slug', '')

    if check_rolename(rolename='', groupname=groupname):
        log_debug(f'Trying to delete group profile -> group: {groupname}.')
        result = delete_group(groupname)
        if result:
            log_debug(f'Group profile successfully deleted! -> group: {groupname}')


# - GroupMember -


@receiver(post_save, sender=GroupMember)
def group_member_changed(sender, instance, created, **kwargs):
    """Signal receiver when a member is added to a group."""

    username = get_user_name(instance)
    groupname = get_group_profile_name(instance)

    if check_rolename(rolename=username, groupname=groupname):
        log_debug(f'Trying to add set member -> user: {username} group: {groupname}')
        result = set_group_member(username, groupname)
        if result:
            log_debug(f'Member successfully added! -> user: {username} group: {groupname}')


@receiver(post_delete, sender=GroupMember)
def group_member_deleted(sender, instance, **kwargs):
    """Signal receiver when a member is removed from a group."""

    username = get_user_name(instance)
    groupname = get_group_profile_name(instance)

    if check_rolename(rolename=username, groupname=groupname):
        log_debug(f'Trying to unset member -> user: {username} group: {groupname}.')
        result = unset_group_member(username, groupname)
        if result:
            log_debug(f'Member successfully unsetted! -> user: {username} group: {groupname}')
