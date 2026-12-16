"""Module to manage the database."""

import re

import psycopg2
from django.conf import settings
from geonode.security import permissions as geonode_permissions
from psycopg2.extras import RealDictCursor

from .messages import log_debug, log_error


def is_valid_identifier(identifier: str) -> bool:
    """Check if the identifier is a valid PostgreSQL identifier (letters, numbers, underscores, hyphens and dots)"""
    return bool(re.match(r'^[\w.-]+$', identifier))


def get_connection():
    """Get a connection to the database.
    The connection parameters are read from the environment variables."""

    conn_settings = {
        'dbname': settings.SYNC_GEODATABASE_NAME,
        'user': settings.SYNC_POSTGRES_USER,
        'password': settings.SYNC_POSTGRES_PASSWORD,
        'host': settings.SYNC_DATABASE_HOST,
        'port': settings.SYNC_DATABASE_PORT,
    }

    connection = psycopg2.connect(**conn_settings)
    return connection


def get_database_schema() -> tuple:
    """Get the database and schema from the environment variables."""

    geodatabase_name = settings.SYNC_GEODATABASE_NAME
    geodatabase_schema = settings.SYNC_GEODATABASE_SCHEMA
    if not geodatabase_schema or not geodatabase_name:
        message = 'GEONODE_GEODATABASE_SCHEMA or GEONODE_GEODATABASE not defined in settings'
        raise Exception(message)

    return geodatabase_name.lower(), geodatabase_schema.lower()


def select(sql_query: str, params=None, conn=None) -> list:
    """Execute a SELECT query and return the rows."""

    close_connection = conn is None
    if conn is None:
        conn = get_connection()

    rows = None
    params = params or None
    try:
        cursor = conn.cursor(cursor_factory=RealDictCursor)
        if params:
            cursor.execute(sql_query, params)
        else:
            cursor.execute(sql_query)
        rows = cursor.fetchall()
    except Exception as e:
        log_error(e)
    finally:
        cursor.close()
        if close_connection:
            conn.close()

    return rows


def execute(sql_query: str, params=None, conn=None) -> bool:
    """Execute a SQL query and return True if it was successful."""

    close_connection = conn is None
    if conn is None:
        conn = get_connection()

    params = params or None
    result = None
    try:
        cursor = conn.cursor()
        if params:
            cursor.execute(sql_query, params)
        else:
            cursor.execute(sql_query)
        conn.commit()
        result = True
    except Exception as e:
        conn.rollback()
        log_error(e)
    finally:
        cursor.close()
        if close_connection:
            conn.close()

    return result


def setup_database_requirements():
    """Set up the required database roles and permissions."""
    success = create_contributor_role()

    return success


def create_contributor_role(conn=None):
    """Create role "contributor" in postgres and grant permissions to it."""

    geodatabase_name = settings.SYNC_GEODATABASE_NAME
    geodatabase_schema = settings.SYNC_GEODATABASE_SCHEMA
    contributors_role = settings.SYNC_POSTGRES_CONTRIBUTORS_ROLE
    lst_queries = [
        f'GRANT CREATE ON SCHEMA {geodatabase_schema} TO {contributors_role};',
        f'GRANT CONNECT ON DATABASE {geodatabase_name} TO {contributors_role};',
    ]

    close_connection = False
    if not conn:
        conn = get_connection()
        close_connection = True

    try:
        # Create the role if it does not exist
        success = create_role(contributors_role, is_user=False)

        if not success:
            log_debug(f'Could not create role "{contributors_role}". Aborting...')
            return False

        for query in lst_queries:
            execute(sql_query=query, conn=conn)

        return True

    finally:
        if close_connection:
            conn.close()

    return success


def role_exists(conn, rolename: str) -> bool:
    """Check whether the role exists in PostgreSQL."""

    query = 'SELECT 1 FROM pg_roles WHERE rolname = %s;'
    with conn.cursor() as cur:
        cur.execute(query, [rolename])
        return cur.fetchone() is not None


def create_role(rolename: str, is_user: bool) -> bool:
    """Create a role in the database, for a user or a group."""

    success = False
    if not is_valid_identifier(rolename):
        log_error(f'The rolename parameter contains invalid characters. {rolename}')
        return success

    conn = get_connection()
    if role_exists(conn, rolename):
        success = True
    else:
        login = 'WITH LOGIN' if is_user else 'NOLOGIN'
        sql_create_role = f'CREATE ROLE "{rolename}" {login};'
        success = execute(sql_query=sql_create_role, conn=conn)

    if is_user:
        set_log_role(conn, rolename)

    conn.close()

    return success


def delete_role(rolename: str) -> bool:
    """Delete a role from the database."""

    success = False
    schema = get_database_schema()[1]
    if not is_valid_identifier(rolename):
        log_error(f'The rolename parameter contains invalid characters. {rolename}')
        return success

    conn = get_connection()
    params = {'schema': schema, 'rolename': rolename}
    sql_get_grants = 'SELECT grantee, table_name FROM information_schema.role_table_grants WHERE table_schema=%(schema)s and grantee=%(rolename)s GROUP BY grantee, table_name;'
    rows = select(sql_query=sql_get_grants, params=params, conn=conn)
    if rows is None:
        conn.close()
        return False
    success = len(rows) == 0
    for row in rows:
        _table_name = row['table_name']
        _grantee = row['grantee']
        sql_revoke = f'REVOKE ALL PRIVILEGES ON TABLE "{schema}"."{_table_name}" FROM "{_grantee}";'
        success = execute(sql_query=sql_revoke, conn=conn)

    if success:
        sql_drop_role = f'DROP ROLE IF EXISTS "{rolename}";'
        success = execute(sql_query=sql_drop_role, conn=conn)

    conn.close()
    return success


def set_log_role(conn, username) -> bool:
    """Set the kan_sync_ddl_logger role to the user."""

    # sql_execute = f"""DO
    # $$
    # BEGIN
    #     IF EXISTS (
    #         SELECT 1 FROM information_schema.tables
    #         WHERE table_schema = 'public'
    #         AND table_name = 'custom_ddl_changes_log') THEN
    #         GRANT SELECT, INSERT ON TABLE public.custom_ddl_changes_log TO {username};
    #     END IF;
    # END
    # $$;"""

    sql_execute = f"""DO
    $$
    BEGIN
        IF EXISTS (
            SELECT 1 FROM pg_roles WHERE rolname = 'kan_sync_ddl_logger'
        ) THEN
            EXECUTE 'GRANT kan_sync_ddl_logger TO "{username}"';
        END IF;
    END
    $$;"""

    success = execute(sql_query=sql_execute, conn=conn)

    return success


def add_role_to_user(username: str, rolename: str) -> bool:
    """Add a role to a user."""

    success = False
    if not is_valid_identifier(username) or not is_valid_identifier(rolename):
        log_error(f'The username or rolename parameters contain invalid characters. {username} {rolename}')
        return success

    conn = get_connection()
    set_log_role(conn, username)

    sql_set_role = f'GRANT "{rolename}" TO "{username}";'
    success = execute(sql_query=sql_set_role, conn=conn)

    conn.close()
    return success


def remove_role_from_user(username: str, rolename: str) -> bool:
    """Remove a role from a user."""

    success = False
    if not is_valid_identifier(username) or not is_valid_identifier(rolename):
        log_error(f'The username or rolename parameters contain invalid characters. {username} {rolename}')
        return success

    conn = get_connection()
    sql_unset_role = f'REVOKE "{rolename}" FROM "{username}";'
    success = execute(sql_query=sql_unset_role, conn=conn)
    conn.close()
    return success


def change_permissions_on_sequences(conn, rolename: str, dataset: str, schema: str, action: str) -> bool:
    """Grant or revoke USAGE, SELECT privileges on all sequences associated with a table (SERIAL / IDENTITY)."""

    action = action.upper()
    if action not in ('GRANT', 'REVOKE'):
        log_error(f'Invalid action: {action}')
        return False

    preposition = 'TO' if action == 'GRANT' else 'FROM'

    sql = f"""
    DO $$
    DECLARE
        r RECORD;
        stmt text;
    BEGIN
        FOR r IN
            SELECT DISTINCT
                pg_get_serial_sequence(
                    format('%I.%I', '{schema}', '{dataset}'),
                    a.attname
                ) AS seq_name
            FROM pg_class c
            JOIN pg_namespace n ON n.oid = c.relnamespace
            JOIN pg_attribute a ON a.attrelid = c.oid
            WHERE c.relname = '{dataset}'
              AND n.nspname = '{schema}'
              AND a.attnum > 0
              AND NOT a.attisdropped
        LOOP
            IF r.seq_name IS NOT NULL THEN
                stmt := format(
                    '{action} USAGE, SELECT ON SEQUENCE %s {preposition} %I',
                    r.seq_name,
                    '{rolename}'
                );
                EXECUTE stmt;
            END IF;
        END LOOP;
    END $$;
    """

    return bool(execute(sql_query=sql, conn=conn))


def grant_permission(rolename: str, dataset: str, permission_type: str) -> bool:
    """Grant a permission to a role over a table."""

    success = False

    if not is_valid_identifier(rolename) or not is_valid_identifier(dataset):
        log_error(f'The rolename or dataset parameters contain invalid characters. {rolename} {dataset}')
        return success

    schema = get_database_schema()[1]
    permission = None
    grant_sequence = False

    # View
    for perm in geonode_permissions.VIEW_PERMISSIONS + geonode_permissions.DOWNLOAD_PERMISSIONS:
        if perm in permission_type:
            permission = 'SELECT'
            break

    # Edit
    for perm in geonode_permissions.EDIT_PERMISSIONS + geonode_permissions.DATASET_EDIT_DATA_PERMISSIONS:
        if perm in permission_type:
            permission = 'SELECT, INSERT, UPDATE, DELETE'
            grant_sequence = True
            break

    # Administration
    for perm in geonode_permissions.BASIC_MANAGE_PERMISSIONS:
        if perm in permission_type:
            permission = 'ALL PRIVILEGES'
            grant_sequence = True
            break

    if permission:
        conn = get_connection()

        sql_grant = f'GRANT {permission} ON TABLE "{schema}"."{dataset}" TO "{rolename}";'
        success = execute(sql_query=sql_grant, conn=conn)
        if success and grant_sequence:
            success = change_permissions_on_sequences(conn, rolename, dataset, schema, action='GRANT')
        conn.close()
    return success


def revoke_permission(rolename: str, dataset: str) -> bool:
    """Revoke all permissions from a role over a table."""

    success = False
    schema = get_database_schema()[1]

    if not is_valid_identifier(rolename) or not is_valid_identifier(dataset):
        log_error(f'The rolename or dataset parameters contain invalid characters. {rolename} {dataset}')
        return success

    conn = get_connection()
    if role_exists(conn, rolename):
        sql_grant = f'REVOKE ALL PRIVILEGES ON TABLE "{schema}"."{dataset}" FROM "{rolename}";'
        success = execute(sql_query=sql_grant, conn=conn)
        if success:
            success = change_permissions_on_sequences(conn, rolename, dataset, schema, action='REVOKE')
    conn.close()
    return success
