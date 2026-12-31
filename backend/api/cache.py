import json
import logging
import os
import redis.asyncio as redis

log = logging.getLogger("uvicorn.error")
r = redis.from_url(os.environ["REDIS_URL"], decode_responses=True,
                   socket_timeout=0.5, socket_connect_timeout=0.5)
ENABLED = os.getenv("CACHE_ENABLED", "true").lower() == "true"
TTL = 60


async def get(key):
    if not ENABLED:
        return None
    try:
        value = await r.get(key)
        return json.loads(value) if value else None
    except Exception as e:  # Redis mati: fallback ke basis data
        log.warning("Redis mati, baca dari DB: %s", e)
        return None


async def put(key, value):
    if ENABLED:
        try:
            await r.set(key, json.dumps(value), ex=TTL)
        except Exception as e:
            log.warning("Gagal menulis cache: %s", e)


async def invalidate(book_id=None):
    # Hapus semua halaman daftar dan detail buku yang berubah
    try:
        keys = [k async for k in r.scan_iter("books:*")]
        if book_id:
            keys.append(f"book:{book_id}")
        if keys:
            await r.delete(*keys)
    except Exception as e:
        log.warning("Gagal invalidasi cache: %s", e)


async def allowed(ip):
    # Rate limiter fixed window 10 detik; INCR bersifat atomik
    try:
        async with r.pipeline(transaction=True) as p:
            p.incr(f"rate:{ip}")
            p.expire(f"rate:{ip}", 10, nx=True)
            count, _ = await p.execute()
        return count <= int(os.getenv("RATE_LIMIT", "10"))
    except Exception as e:
        log.warning("Rate limiter dilewati, Redis mati: %s", e)
        return True
