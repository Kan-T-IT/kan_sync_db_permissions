"""Module for synchronizing user and group permissions with PostgreSQL roles."""

from collections import defaultdict
from time import sleep

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from geonode.groups.models import GroupMember, GroupProfile
from geonode.layers.models import Dataset
from guardian.models import GroupObjectPermission, UserObjectPermission

from .constants import GEOSERVER_STORE, GEOSERVER_WORKSPACE
from .database import add_role_to_user, grant_permission, remove_role_from_user, revoke_permission
from .messages import log_debug

User = get_user_model()

EXCLUDED_USERS = {'admin', 'AnonymousUser'}
EXCLUDED_GROUPS = {'anonymous', 'registered-members', 'contributors'}


def get_dataset_name(dataset: Dataset) -> str:
    """Extract the dataset name from the Dataset object, handling alternate names and namespaces."""

    dataset_name = dataset.alternate or ''
    if ':' in dataset_name:
        dataset_name = dataset_name.split(':')[1]

    return dataset_name


def sync_all():
    """Synchronize all user and group permissions with PostgreSQL roles."""

    # 1- Retrieve all groups and users in the system

    groups = Group.objects.all()  # GroupProfile.objects.all()
    users = User.objects.all()

    filtered_groups = [g for g in groups if g.name not in ['anonymous', 'registered-members', 'contributors']]
    filtered_users = [u for u in users if u.username not in ['admin', 'AnonymousUser']]

    valid_usernames = [u.username for u in filtered_users]
    valid_groups = [g.name for g in filtered_groups]

    # 2- Clean those assignments in the database, i.e., remove all group roles from the users assigned to each group.
    log_debug('Cleaning role assignments for users...')
    for user in filtered_users:
        for group in filtered_groups:
            remove_role_from_user(user.username, group.name)

    # 3- Iterate through each group and its members, and assign those group roles in the database.
    log_debug('Reassigning role assignments for users...')
    for group in filtered_groups:
        group_profile = GroupProfile.objects.filter(slug=group.name).first()
        if not group_profile:
            log_debug(f'No GroupProfile found for group {group.name}, skipping.')
            continue

        members = GroupMember.objects.filter(group__slug=group_profile.slug)
        for member in members:
            if member.user.username not in filtered_users:
                continue

            user = member.user
            add_role_to_user(user.username, group.name)
            sleep(0.1)

    # 4- Retrieve all datasets to synchronize
    datasets = Dataset.objects.filter(workspace=GEOSERVER_WORKSPACE, store=GEOSERVER_STORE).order_by('alternate')
    user_perms = UserObjectPermission.objects.select_related('user', 'permission').filter(
        object_pk__in=[d.pk for d in datasets]
    )
    group_perms = GroupObjectPermission.objects.select_related('group', 'permission').filter(
        object_pk__in=[d.pk for d in datasets]
    )

    user_perms_by_dataset = defaultdict(list)
    for up in user_perms:
        user_perms_by_dataset[up.object_pk].append(up)

    group_perms_by_dataset = defaultdict(list)
    for gp in group_perms:
        group_perms_by_dataset[gp.object_pk].append(gp)

    for dataset in datasets:
        dataset_name = get_dataset_name(dataset)
        log_debug(f'Synchronizing permissions on layer {dataset_name}')

        log_debug('Removing permissions from users and groups...')
        for username in valid_usernames:
            revoke_permission(username, dataset_name)

        for groupname in valid_groups:
            revoke_permission(groupname, dataset_name)

        _user_perms = user_perms_by_dataset.get(str(dataset.pk), [])
        if _user_perms:
            log_debug('Reassigning user permissions...')
            for up in _user_perms:
                username = up.user.username
                if username in EXCLUDED_USERS:
                    continue

                grant_permission(username, dataset_name, up.permission.codename)

        _group_perms = group_perms_by_dataset.get(str(dataset.pk), [])
        if _group_perms:
            log_debug('Reassigning group permissions...')
            for gp in _group_perms:
                groupname = gp.group.name
                if groupname in EXCLUDED_GROUPS:
                    continue

                grant_permission(groupname, dataset_name, gp.permission.codename)

        sleep(0.3)
