# GANGNET CORE — Backend

Initial backend foundation for the GANGNET multi-tenant PasarGuard reseller platform.

## Local setup

```bash
cd backend
python -m venv .venv
# Windows PowerShell:
.venv\\Scripts\\Activate.ps1
# Linux/macOS:
# source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload
```

Health check: `GET http://127.0.0.1:8000/health`

## Security boundary

- Reseller-facing services must call the GANGNET backend, never PasarGuard directly.
- Tenant identity must be derived from authenticated server-side claims, not trusted request fields.
- Every tenant-owned database query must be tenant-scoped.
- Never commit real credentials or production secrets.
- PasarGuard endpoint paths and payloads remain disabled until verified against the deployed API version.
