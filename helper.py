"""Helper functions for managing permissions and groups."""

from .database import (
    add_role_to_user,
    create_role,
    delete_role,
    grant_permission,
    remove_role_from_user,
    revoke_permission,
)


def set_permission(username: str, group: str, dataset: str, permission_data: list) -> bool:
    """Set permission for user or group on dataset."""

    is_user = True
    if group:
        is_user = False

    rolename = username or group
    success = False
    if create_role(rolename, is_user):
        success = grant_permission(rolename, dataset, permission_type=permission_data)

    return success


def delete_permission(username: str, group: str, dataset: str) -> bool:
    """Delete permission for user or group on dataset."""

    rolename = username or group
    return revoke_permission(rolename, dataset)


def set_group_member(username: str, groupname: str) -> bool:
    """Add user to group. If group or user does not exist, create them."""

    success = create_role(groupname, is_user=False)
    if not success:
        return False

    success = create_role(username, is_user=True)
    if not success:
        return False

    return add_role_to_user(username, groupname)


def unset_group_member(username: str, groupname: str) -> bool:
    """Remove user from group."""

    return remove_role_from_user(username, groupname)


def delete_group(groupname: str) -> bool:
    """Delete a role by groupname."""

    return delete_role(groupname)


def delete_user(username: str) -> bool:
    """Delete a role by username."""

    return delete_role(username)
