# Bot architecture

- Keep the existing aiogram/Railway Python runtime; do not migrate this bot into the Lovable web runtime.
- Persist added administrators and auction channels in separate database tables so they survive process restarts.
- Keep configured owner IDs immutable and update the runtime admin set in place so all existing authorization paths see changes immediately.
- Use local menu/edit helpers for photo captions; never monkey-patch aiogram message methods, because unrelated handlers must retain normal behavior.
- Deploys run from `.github/workflows/deploy.yml` on every push to `main` (Railway API with the `RAILWAY_TOKEN` repo secret), because Railway has no GitHub access to this repo.
- Keep administration in Telegram `/admin` and expose only `/healthz` over HTTP, because the Mini App has been removed.
- Keep menu images in `bot/img` independently of web files so removing web pages does not remove bot banners.
- Reset Telegram’s saved global menu button to commands on startup so older web-app buttons stop appearing.
