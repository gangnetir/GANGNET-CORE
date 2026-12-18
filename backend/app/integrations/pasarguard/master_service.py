from __future__ import annotations

import secrets
from dataclasses import dataclass

from pasarguard import (
    OPENAPI_VERSION,
    AdminAccountStatus,
    AdminCreate,
    AdminRoleCreate,
    AdminsPermissions,
    APIKeysPermissions,
    CRUDPermissions,
    GroupCreate,
    HostsPermissions,
    HwidsPermissions,
    NodesPermissions,
    PasarguardAPI,
    PermissionScope,
    RoleAccess,
    RolePermissions,
    SettingsPermissions,
    SystemPermissions,
    UsersPermissions,
)


@dataclass(frozen=True)
class PasarGuardConnection:
    panel_version: str
    admin_username: str
    is_sudo: bool


@dataclass(frozen=True)
class ProvisionedResellerAdmin:
    admin_id: int
    admin_username: str
    admin_password: str
    role_id: int
    group_id: int


class MasterPasarGuardService:
    """Uses the central API key only inside the backend; never returns or logs it."""

    def __init__(self, base_url: str, api_key: str, timeout: float = 15.0):
        if not base_url or not api_key:
            raise ValueError("PasarGuard base URL and API key are required")
        self.base_url = base_url
        self.api_key = api_key
        self.timeout = timeout

    def _master_client(self):
        return PasarguardAPI(
            base_url=self.base_url,
            api_key=self.api_key,
            verify=True,
            timeout=self.timeout,
        )

    async def list_inbounds(self) -> list[str]:
        async with self._master_client() as api:
            return await api.get_inbounds()

    async def verify_connection(self) -> PasarGuardConnection:
        async with self._master_client() as api:
            admin = await api.get_current_admin()
        return PasarGuardConnection(
            panel_version=OPENAPI_VERSION,
            admin_username=admin.username,
            is_sudo=bool(admin.is_sudo),
        )

    async def verify_reseller_admin(
        self, *, admin_id: int, admin_username: str, admin_password: str,
        role_id: int, group_id: int,
    ) -> None:
        """Verify the linked credentials and the exact server-side role/group boundary."""
        if min(admin_id, role_id, group_id) <= 0:
            raise ValueError("PasarGuard IDs must be positive")

        async with self._master_client() as master_api:
            page = await master_api.get_admins(ids=[admin_id], limit=1)
            matches = [item for item in page.admins if item.id == admin_id]
            if len(matches) != 1:
                raise ValueError("PasarGuard admin ID was not found uniquely")
            admin = matches[0]
            if admin.username != admin_username or admin.is_disabled or admin.is_limited:
                raise ValueError("PasarGuard reseller admin identity or status is invalid")
            if admin.role is None or admin.role.id != role_id:
                raise ValueError("PasarGuard reseller admin is not assigned to the requested role")

            role = await master_api.get_role(role_id=role_id)
            if role.id != role_id or role.is_owner:
                raise ValueError("PasarGuard reseller role is invalid or has owner privileges")
            allowed_groups = list((role.access.allowed_group_ids if role.access else None) or [])
            if allowed_groups != [group_id]:
                raise ValueError("PasarGuard role must be restricted to exactly the assigned tenant group")
            permissions = role.permissions
            users_permissions = permissions.users if permissions else None
            if users_permissions is None:
                raise ValueError("PasarGuard reseller role has no explicit own-user permissions")
            required_own_permissions = (
                "create", "read", "read_simple", "update", "delete",
                "reset_usage", "revoke_sub", "activate_next_plan",
            )
            if any(getattr(users_permissions, name, None) != PermissionScope.OWN for name in required_own_permissions):
                raise ValueError("PasarGuard reseller user permissions are not limited to own users")
            if getattr(users_permissions, "set_owner", None) is not False:
                raise ValueError("PasarGuard reseller role must not change user ownership")
            for category in (
                "admins", "nodes", "groups", "hosts", "templates", "client_templates",
                "cores", "settings", "system", "hwids", "admin_roles", "api_keys",
            ):
                permission_model = getattr(permissions, category, None)
                if permission_model is None:
                    continue
                values = (
                    permission_model.model_dump(mode="python", exclude_none=True).values()
                    if hasattr(permission_model, "model_dump")
                    else vars(permission_model).values()
                )
                if any(value is True or (isinstance(value, int) and not isinstance(value, bool) and value > 0) for value in values):
                    raise ValueError(f"PasarGuard reseller role has forbidden {category} permissions")

        async with PasarguardAPI(
            base_url=self.base_url, verify=True, timeout=self.timeout,
        ) as reseller_api:
            token = await reseller_api.get_token(username=admin_username, password=admin_password)
            identity = await reseller_api.get_current_admin(token=token.access_token)
            if identity.id != admin_id or identity.username != admin_username:
                raise ValueError("Reseller credentials do not authenticate as the linked admin")
            if identity.role is None or identity.role.id != role_id:
                raise ValueError("Reseller credentials resolve to a different role")

    async def cleanup_reseller_admin(self, *, admin_id: int, role_id: int, group_id: int) -> None:
        async with self._master_client() as api:
            for action in (
                lambda: api.remove_admin_by_id(admin_id),
                lambda: api.delete_role(role_id),
                lambda: api.remove_group(group_id),
            ):
                try:
                    await action()
                except Exception:
                    pass

    async def provision_reseller_admin(
        self, *, tenant_slug: str, admin_username: str, quota_bytes: int,
        inbound_tags: list[str],
    ) -> ProvisionedResellerAdmin:
        """Create an isolated group, least-privilege role and reseller admin."""
        if quota_bytes <= 0:
            raise ValueError("Reseller quota must be greater than zero")
        selected_tags = list(dict.fromkeys(tag.strip() for tag in inbound_tags if tag.strip()))
        if not selected_tags:
            raise ValueError("At least one inbound tag must be selected")

        password = secrets.token_urlsafe(24)
        group_id = role_id = admin_id = None
        async with self._master_client() as api:
            master_admin = await api.get_current_admin()
            if not master_admin.is_sudo:
                raise ValueError("Central PasarGuard API credential must belong to a sudo admin")
            available_tags = set(await api.get_inbounds())
            if not set(selected_tags).issubset(available_tags):
                raise ValueError("One or more selected inbound tags do not exist on PasarGuard")

            try:
                group = await api.create_group(
                    GroupCreate(name=f"gn-{tenant_slug}", inbound_tags=selected_tags)
                )
                group_id = int(group.id)

                role = await api.create_role(
                    AdminRoleCreate(
                        name=f"gn-{tenant_slug}",
                        access=RoleAccess(
                            require_template=False,
                            allowed_group_ids=[group_id],
                        ),
                        permissions=RolePermissions(
                            users=UsersPermissions(
                                create=PermissionScope.OWN,
                                read=PermissionScope.OWN,
                                read_simple=PermissionScope.OWN,
                                update=PermissionScope.OWN,
                                delete=PermissionScope.OWN,
                                reset_usage=PermissionScope.OWN,
                                revoke_sub=PermissionScope.OWN,
                                set_owner=False,
                                activate_next_plan=PermissionScope.OWN,
                            ),
                            admins=AdminsPermissions(
                                create=False, read=False, read_simple=False,
                                update=False, delete=False, reset_usage=False, passkeys=False,
                            ),
                            nodes=NodesPermissions(
                                create=False, read=False, read_simple=False, update=False,
                                delete=False, reconnect=False, update_core=False, logs=False, stats=False,
                            ),
                            groups=CRUDPermissions(
                                create=False, read=False, read_simple=False, update=False, delete=False,
                            ),
                            hosts=HostsPermissions(create=False, read=False, update=False),
                            templates=CRUDPermissions(
                                create=False, read=False, read_simple=False, update=False, delete=False,
                            ),
                            client_templates=CRUDPermissions(
                                create=False, read=False, read_simple=False, update=False, delete=False,
                            ),
                            cores=CRUDPermissions(
                                create=False, read=False, read_simple=False, update=False, delete=False,
                            ),
                            settings=SettingsPermissions(read=False, read_general=False, update=False),
                            system=SystemPermissions(read=False),
                            hwids=HwidsPermissions(read=False, delete=False),
                            admin_roles=CRUDPermissions(
                                create=False, read=False, read_simple=False, update=False, delete=False,
                            ),
                            api_keys=APIKeysPermissions(
                                create=False, read=False, read_simple=False, update=False, delete=False,
                            ),
                        ),
                    )
                )
                role_id = int(role.id)

                admin = await api.create_admin(
                    AdminCreate(
                        username=admin_username,
                        password=password,
                        role_id=role_id,
                        status=AdminAccountStatus.ACTIVE,
                        data_limit=quota_bytes,
                        note="Managed by GANGNET CORE",
                    )
                )
                if admin.id is None:
                    raise RuntimeError("PasarGuard did not return the created admin ID")
                admin_id = int(admin.id)

                await self.verify_reseller_admin(
                    admin_id=admin_id,
                    admin_username=admin_username,
                    admin_password=password,
                    role_id=role_id,
                    group_id=group_id,
                )
                return ProvisionedResellerAdmin(
                    admin_id=admin_id,
                    admin_username=admin_username,
                    admin_password=password,
                    role_id=role_id,
                    group_id=group_id,
                )
            except Exception:
                # Best-effort rollback in reverse dependency order; do not leak upstream errors.
                if admin_id is not None:
                    try:
                        await api.remove_admin_by_id(admin_id)
                    except Exception:
                        pass
                if role_id is not None:
                    try:
                        await api.delete_role(role_id)
                    except Exception:
                        pass
                if group_id is not None:
                    try:
                        await api.remove_group(group_id)
                    except Exception:
                        pass
                raise
