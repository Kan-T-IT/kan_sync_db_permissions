# KAN SYNC DB PERMISSIONS
# =======================

## Overview

This module identifies permission changes made to users or groups in GeoNode on the different layers and translates them into roles and permissions in the PostgreSQL database so that these changes are reflected in direct database connections.

Synchronized permissions:
- View (`view`)
- Edit (`edit`)
- Download (`download`) (interpreted the same way as view)
- Administration (`admin`)

#### Handling the contributors group
Additionally, the component monitors user membership in the `contributors` group in GeoNode:
- When a user is assigned to that group, they are granted a specific role in PostgreSQL with permissions to create new layers (for example, creating tables and associated objects).
- When the user is removed from the group, the corresponding role is revoked, removing database creation privileges.

This mechanism ensures that the ability to publish new layers stays aligned with the permission policy defined in GeoNode, both for web access and direct database connections.

#### Forced permission synchronization
The component includes the **sync_permissions** management command, which allows manually forcing a full synchronization of permissions and groups between GeoNode and the PostgreSQL database.

This command is especially useful in scenarios such as:
- Initial installations on environments with pre-existing layers.
- Situations where roles and privileges in the database need to be rebuilt due to massive configuration changes.
- Fixing occasional inconsistencies between permissions defined in GeoNode and effective permissions in PostgreSQL.

When executed, the process iterates over all layers registered in GeoNode and reapplies the current access policies, ensuring full alignment between the layer catalog and direct database-level access privileges.

Run it as follows:

```bash
python manage.py sync_permissions
```

(Keep in mind that execution times depend on the number of layers, users, and groups defined in GeoNode.)

## IMPORTANT:
The `SYNC_DB_PERMISSIONS_BLACKLIST` variable must include the names of all database roles and users that should not be modified, for example PostgreSQL default roles such as `admin`, `postgres`, `public`, `anonymous`, etc. Otherwise, the module could delete permissions or roles that are important for the database to function.

## Requirements
- GeoNode >= 4.4.0

## Installation

1. Add the repository submodule in the `geonode/modules` folder:

```bash
git submodule add -b main https://github.com/Kan-T-IT/kan_sync_db_permissions.git geonode/modules/kan_sync_db_permissions
```
2. Update submodules:

```bash
git submodule update --init --recursive
```

3. Add the `geonode.modules.kan_sync_db_permissions` application to `INSTALLED_APPS` in `settings.py`:

   ```python
   INSTALLED_APPS = [
       ...
       'geonode.modules.kan_sync_db_permissions',
   ]
   ```

4. Add the following variables to `settings.py`:

   ```python
   SYNC_POSTGRES_USER = os.getenv("POSTGRES_USER")
   SYNC_POSTGRES_PASSWORD = os.getenv("POSTGRES_PASSWORD")
   SYNC_DATABASE_HOST = os.getenv("DATABASE_HOST")
   SYNC_DATABASE_PORT = os.getenv("DATABASE_PORT", 5432)

   SYNC_GEODATABASE_NAME = os.getenv("GEONODE_GEODATABASE")
   SYNC_GEODATABASE_SCHEMA = os.getenv("GEONODE_GEODATABASE_SCHEMA")
   SYNC_GEODATABASE_USER = os.getenv("GEONODE_GEODATABASE_USER", "geonode_data")
   SYNC_GEODATABASE_PASSWORD = os.getenv("GEONODE_GEODATABASE_PASSWORD")
   SYNC_DEFAULT_DATASTORE = os.getenv("DEFAULT_BACKEND_DATASTORE", "datastore")
   SYNC_DB_PERMISSIONS_BLACKLIST = os.getenv("SYNC_DB_PERMISSIONS_BLACKLIST", "admin,administrator,root,superuser,postgres,geonode,geonode_data,public,anonymous").split(",")
   SYNC_POSTGRES_CONTRIBUTORS_ROLE = os.getenv("SYNC_POSTGRES_CONTRIBUTORS_ROLE", "kan_sync_contributor").lower()

   SYNC_DDL_LOGGER_ROLE = os.getenv("SYNC_DDL_LOGGER_ROLE", "kan_sync_ddl_logger").lower()
   ```
