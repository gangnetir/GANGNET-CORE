# GANGNET CORE Backend

Backend control plane for the GANGNET multi-tenant PasarGuard reseller platform.

## Architecture

- One central PasarGuard installation is owned by GANGNET.
- The master API key is used only by the backend.
- Every reseller receives a dedicated PasarGuard group, a least-privilege role restricted to exactly that group, and a separate admin account.
- The reseller bot token is verified with Telegram and encrypted at rest.
- Every Telegram bot is protected by an explicit operator allowlist; unknown users cannot run management commands.
- Bot identity maps to a tenant on the server; callers cannot choose a tenant ID.
- Wallets, customers, ledger entries, VPN accounts and audit events are tenant-scoped.
- Subscription URLs and reseller admin passwords are encrypted with Fernet.

## API

### Master

- \`POST /api/v1/auth/master\` — master username/password login.
- \`POST /api/v1/auth/bot\` — exchange master or registered reseller bot token for a short-lived JWT.
- \`POST /api/v1/master/tenants\` — create a tenant and its initial wallet.
- \`GET /api/v1/master/tenants\` — list tenants.
- \`GET /api/v1/master/pasarguard/connection\` — test the central API key (master-only).
- \`GET /api/v1/master/pasarguard/inbounds\` — retrieve available inbound tags.
- \`POST /api/v1/master/tenants/{tenant_id}/provision\` — automatically create the tenant group, restricted role and admin; verify the resulting scope; store the password encrypted; return the generated password once.
- \`POST /api/v1/master/tenants/{tenant_id}/bot\` — verify and register/rotate a reseller bot token and its authorized Telegram user IDs.
- \`PATCH /api/v1/master/tenants/{tenant_id}/status\` — suspend/reactivate a tenant.
- \`PATCH /api/v1/master/tenants/{tenant_id}/pricing\` — set the reseller selling price per GB.
- \`PATCH /api/v1/master/tenants/{tenant_id}/branding\` — set tenant brand name, color and logo URL.
- \`POST /api/v1/master/tenants/{tenant_id}/wallet/credit\` — credit wallet with a unique ledger reference.

### Reseller

- \`GET /api/v1/reseller/me\` — current tenant and wallet.
- \`GET/POST /api/v1/reseller/customers\` — tenant-scoped customer management.
- \`GET/POST /api/v1/reseller/users\` — list/create VPN users using the reseller's restricted PasarGuard admin.
- \`GET /api/v1/reseller/users/{username}/subscription\` — retrieve the tenant's encrypted subscription URL.
- \`POST /api/v1/reseller/wallet/debit\` — debit the authenticated reseller wallet.

## Installation

From the repository root on Ubuntu:

\`\`\`bash
chmod +x install.sh
./install.sh
\`\`\`

The interactive installer requests the PasarGuard root URL and API key without echoing the key, generates application/database secrets, asks for the master login, Telegram bot token and numeric Telegram administrator IDs, verifies that the API key belongs to a sudo administrator, tests the connection, then starts the Docker Compose stack. The master bot denies management commands to every Telegram account not in this allowlist. For each reseller bot, enter its bot token and a separate comma-separated allowlist in the master dashboard; without a valid allowlist the worker will not start that bot. The secret file is \`backend/.env\` with restrictive file permissions. Re-running the installer preserves existing settings and database state unless the PasarGuard connection is explicitly changed.

Use the panel root URL, such as \`https://sub.gangnet.ir\`, not the dashboard hash route.

## Local development (Windows PowerShell)

\`\`\`powershell
cd backend
py -3.12 -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
uvicorn app.main:app --reload
\`\`\`

Development mode creates tables automatically. Production runs Alembic migrations during API container startup.

## Secrets

Set \`FERNET_KEY\`, \`MASTER_USERNAME\`, \`MASTER_PASSWORD_HASH\`, \`MASTER_BOT_TOKEN\`, \`MASTER_TELEGRAM_ADMIN_IDS\`, \`SECRET_KEY\`, \`POSTGRES_PASSWORD\`, \`PASARGUARD_BASE_URL\` and \`PASARGUARD_API_KEY\` in \`.env\`. Never commit, paste into frontend code, or log \`.env\` values.

## Deployment

- Production requires PostgreSQL and strong random secrets.
- Keep the API and dashboard bound to localhost behind a TLS reverse proxy.
- Do not expose PostgreSQL publicly.
- The PasarGuard API key must remain backend-only.
- Review backups and restore procedures before serving real customers.

## Current release gates

Automatic reseller Admin/Role/Group provisioning and server-side group-scope verification are implemented and unit-tested with mocked SDK responses. Live-panel end-to-end verification is still required. Renewal/traffic modification, payment settlement, wallet holds/refunds, production monitoring, recovery workflows, MFA, rate limiting, and final UI polish remain incomplete. Do not treat this branch as a production-ready public release until those gates are completed.

The central PasarGuard client is pinned to SDK 2.5.0, targeting PasarGuard OpenAPI 5.6.0.
