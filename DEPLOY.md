# Inventory IQ on Vercel

```mermaid
flowchart LR
  U[Staff browser] -->|HTTPS| V[Vercel, Mumbai bom1]
  V --> F[FastAPI function: app/main.py<br/>login, roles, billing API, static pages]
  F -->|pooled connection| P[(PostgreSQL, same region)]
  P --> B[(Backups)]
```

Nothing is stored on Vercel's disk. All data, photos and files live in PostgreSQL.

## Steps
1. Create a PostgreSQL database (for example Neon or Supabase) in or near Mumbai. Copy its **pooled** connection string.
2. Push this folder to a private GitHub repository and import it in Vercel (or run `vercel deploy`).
3. Add environment variables: `DATABASE_URL`, `APP_USER`, `APP_PASSWORD`, `SECRET_KEY`. Optional: `CASHIER_USER`, `CASHIER_PASSWORD`. Do not set `DEMO_MODE`.
4. Deploy, open `/health`, then log in.

Use separate databases for Preview and Production.

## Limits
- Failed-login blocking is kept per function instance, so also add a Vercel Firewall rate limit on `/api/login`.
- Tables are created automatically, but changes to existing columns need migrations.
- Turn on backups at the database provider and test a restore.
