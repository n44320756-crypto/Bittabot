"""StarsTG Partner Purchase API mijoz (https://api.starstg.uz/api/purchase/v1/docs).
Kalit Railway Variables'da: STARSTG_API_KEY."""
import os

import aiohttp

BASE = "https://api.starstg.uz/api/purchase"


def enabled() -> bool:
    return bool(os.getenv("STARSTG_API_KEY"))


async def call(method: str, path: str, body: dict | None = None, timeout: int = 40):
    """(http_status, json) qaytaradi. Tarmoq xatosida (0, {'error': ...})."""
    headers = {"X-API-Key": os.getenv("STARSTG_API_KEY", ""), "Content-Type": "application/json"}
    try:
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=timeout)) as s:
            async with s.request(method, BASE + path, json=body, headers=headers) as r:
                try:
                    data = await r.json(content_type=None)
                except Exception:
                    data = {"error": await r.text()}
                return r.status, data or {}
    except Exception as e:
        return 0, {"error": f"tarmoq: {e}"}


async def balance():
    return await call("GET", "/v1/balance")


async def send_stars(username: str, stars: int, key: str):
    """Stars yuborish (50–10000). Muvaffaqiyat: (True, data). Idempotent: bir xil key ikki marta yechmaydi."""
    st, d = await call("POST", "/v1/stars", {"username": username.lstrip("@"), "stars": int(stars), "idempotency_key": key})
    ok = st in (200, 201) and d.get("success") is not False and d.get("status", "completed") not in ("failed", "refunded")
    return ok, d if ok else {**d, "http": st}
