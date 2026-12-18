# GANGNET CORE Dashboard

Persian RTL React + TypeScript dashboard for master and reseller roles.

## Development

```powershell
cd frontend
npm install
npm run dev
```

Vite proxies `/api` to `http://127.0.0.1:8000`. Start the backend first.

## Build

```powershell
npm run build
```

The master dashboard creates tenants, sets per-GB pricing and branding, and links a pre-created restricted PasarGuard admin. The reseller dashboard manages customers, creates VPN users through its own PasarGuard admin, and retrieves subscription links.
