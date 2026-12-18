# GANGNET CORE Backend

Backend foundation for the GANGNET central control plane.

## Target architecture

- One central PasarGuard installation is owned by GANGNET.
- Master Bot and master API credentials operate the central installation through the backend.
- Every reseller receives a distinct PasarGuard admin identity, a restricted role, and an isolated group/resource boundary on that same installation. This is not a separate PasarGuard installation.
- Each reseller bot has its own Telegram token. Tokens are verified with Telegram and stored encrypted with Fernet.
- A reseller bot exchanges its token for a short-lived GANGNET JWT. Tenant identity is derived from that verified bot record, never from caller-supplied tenant IDs.
- Customer, wallet, ledger, and audit records are tenant-scoped.

## API currently implemented

- `POST /api/v1/auth/master` — master username/password login.
- `POST /api/v1/auth/bot` — exchange master or registered reseller bot token for JWT.
- `POST /api/v1/master/tenants` — create tenant and initial wallet.
- `GET /api/v1/master/tenants` — list tenants (safe response schema).\n- `GET /api/v1/master/pasarguard/connection` — verify the central API-key connection (master-only; key remains server-side).\n- `PUT /api/v1/master/tenants/{tenant_id}/pasarguard-admin` — bind a pre-created reseller admin, restricted role and group; encrypt the panel password at rest.\n- `PATCH /api/v1/master/tenants/{tenant_id}/status` — suspend/reactivate a tenant.\n- `PATCH /api/v1/master/tenants/{tenant_id}/pricing` — set the reseller selling price per GB.\n- `PATCH /api/v1/master/tenants/{tenant_id}/branding` — set tenant brand name, color and logo URL.\n- `PUT /api/v1/master/tenants/{tenant_id}/pasarguard-admin` — bind a pre-created reseller admin, role and group; encrypt its panel password at rest.\n- `PATCH /api/v1/master/tenants/{tenant_id}/status` — suspend/reactivate a tenant; activation requires a linked admin, role and group.
- `POST /api/v1/master/tenants/{tenant_id}/bot` — verify and register/rotate reseller bot token.
- `POST /api/v1/master/tenants/{tenant_id}/wallet/credit` — credit wallet with unique ledger reference.\n- `POST /api/v1/reseller/wallet/debit` — debit the authenticated reseller wallet.\n- `POST /api/v1/reseller/wallet/debit` — debit the authenticated reseller wallet.
- `GET /api/v1/reseller/me` — current tenant and wallet.
- `GET/POST /api/v1/reseller/customers` — tenant-scoped customer management.\n- `GET/POST /api/v1/reseller/users` — list/create VPN users through that reseller’s own PasarGuard admin account.\n- `GET /api/v1/reseller/users/{username}/subscription` — retrieve that tenant’s encrypted subscription link.\n\nThe React dashboard is in `../frontend`. It supports master tenant management and reseller customer/account management. The Compose stack serves it on `127.0.0.1:8080`.

## Local development (Windows PowerShell)

```powershell
cd backend
py -3.12 -m venv .venv
.venv\\Scripts\\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
uvicorn app.main:app --reload
```

Development mode creates tables automatically. Production uses Alembic:

```powershell
alembic upgrade head
```

## Secret setup

Generate a Fernet key:
```powershell
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

Generate a master password hash:
```powershell
python -c "from pwdlib import PasswordHash; print(PasswordHash.recommended().hash('REPLACE-WITH-A-LONG-UNIQUE-PASSWORD'))"
```

Store these values in `.env` as `FERNET_KEY` and `MASTER_PASSWORD_HASH`. Also set `MASTER_USERNAME`, `MASTER_BOT_TOKEN`, and a cryptographically random `SECRET_KEY`. Never commit `.env`.

## Deployment

- Configure a strong PostgreSQL password and all application secrets.
- Set `ENVIRONMENT=production`. Configure `PASARGUARD_BASE_URL` to the panel root URL (not the dashboard hash route) and `PASARGUARD_API_KEY` only in the backend `.env`; the SDK sends it in the `X-API-Key` header. Never place this key in frontend settings, bot messages, GitHub, or logs.
- Run migrations before starting the API.
- Run behind a TLS reverse proxy; the compose file binds the API to localhost.
- Do not expose PostgreSQL publicly.

## Remaining integration work

The tenant, auth, wallet credit/debit, per-tenant pricing, customer registry, encrypted bot registration, dynamic polling bot worker, tenant-scoped VPN user creation, encrypted subscription links, migrations, deployment compose, and audit foundations are committed. Reseller Admin/Role/Group creation and scope verification are implemented in the backend; live-panel end-to-end verification, renewal/traffic modification, wallet holds/refunds, payment settlement, and branding-host customization remain incomplete. The current frontend is an initial dashboard, not a fully polished production UI. The central PasarGuard API client is pinned to SDK 2.5.0 for panel OpenAPI 5.6.0. The master API key is read only by the backend. Reseller user creation now sends only the tenant's assigned `group_id` (never all groups), and fails closed if PasarGuard does not confirm that exact group assignment. Provisioning now generates a role restricted to exactly one tenant group, disables unrelated management permissions, verifies the resulting Admin and role against PasarGuard, and rolls back remote resources if verification fails. Live-panel verification remains pending.
