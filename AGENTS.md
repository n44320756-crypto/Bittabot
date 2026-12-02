# Bot architecture

- Keep the existing aiogram/Railway Python runtime; do not migrate this bot into the Lovable web runtime.
- Persist added administrators and auction channels in separate database tables so they survive process restarts.
- Keep configured owner IDs immutable and update the runtime admin set in place so all existing authorization paths see changes immediately.
- Use local menu/edit helpers for photo captions; never monkey-patch aiogram message methods, because unrelated handlers must retain normal behavior.
