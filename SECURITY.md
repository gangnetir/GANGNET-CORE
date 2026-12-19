# Security Policy

## Reporting a vulnerability

Do not publish exploit details, credentials, personal data, or a working proof of concept in a public issue.

Send a private report to the repository owner through GitHub. Include:
- affected component and version/commit;
- impact and conditions required to reproduce;
- concise reproduction steps;
- logs or screenshots only after removing tokens, API keys, passwords, subscription links, and personal data.

Allow the maintainer reasonable time to investigate and prepare a fix before public disclosure.

## Secret handling

- Never commit `.env`, database dumps, private keys, API keys, bot tokens, passwords, or production logs.
- Treat any credential exposed in a commit, issue, screenshot, or chat as compromised and replace it through the owning service.
- Keep PasarGuard master credentials on the server side. Do not place them in frontend bundles or browser storage.
- Restrict file permissions on production environment files and backups.
- Do not include secrets or full authorization headers in logs or error responses.

## Deployment baseline

- Use HTTPS for public endpoints and protect administrative routes.
- Keep dependencies and the host operating system patched.
- Back up the database and test restoration.
- Use least-privilege accounts and verify tenant isolation before enabling real tenants.
- Review audit logs and alert on repeated authentication or provisioning failures.

This document is a reporting guide, not a claim that the application has completed a security audit.
