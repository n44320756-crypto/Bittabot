# Bot architecture

- Keep the existing aiogram/Railway Python runtime; do not migrate this bot into the Lovable web runtime.
- Persist added administrators and auction channels in separate database tables so they survive process restarts.
- Keep configured owner IDs immutable and update the runtime admin set in place so all existing authorization paths see changes immediately.
- Use local menu/edit helpers for photo captions; never monkey-patch aiogram message methods, because unrelated handlers must retain normal behavior.
- Deploys run from `.github/workflows/deploy.yml` on every push to `main` (Railway API with the `RAILWAY_TOKEN` repo secret), because Railway has no GitHub access to this repo.
- `/app/admin` is the single admin panel; add every new admin feature there (it calls both `/wapi/admin/*` and the older `/api/*` endpoints).
