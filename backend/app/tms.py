import asyncio, random, time
from collections import deque
from typing import Any
import httpx
from .config import settings

class RateLimiter:
    def __init__(self, limit=28):
        self.limit = limit
        self.calls = deque()
        self.lock = asyncio.Lock()
    async def wait(self):
        async with self.lock:
            now = time.monotonic()
            while self.calls and now - self.calls[0] >= 60: self.calls.popleft()
            if len(self.calls) >= self.limit:
                await asyncio.sleep(max(0.05, 60 - (now - self.calls[0])))
            self.calls.append(time.monotonic())

class TMSClient:
    def __init__(self, api_key: str | None = None):
        self.base = settings.tms_base_url.rstrip("/")
        self.key = api_key or settings.tms_api_key
        self.limiter = RateLimiter(settings.tms_requests_per_minute)
        self.client = httpx.AsyncClient(timeout=settings.tms_timeout_seconds)
    async def close(self): await self.client.aclose()
    async def request(self, method: str, path: str, *, json=None, params=None, idempotency_key=None):
        if not self.key: raise RuntimeError("TMS_API_KEY is not configured")
        headers = {"Authorization": f"Bearer {self.key}", "Accept": "application/json"}
        if idempotency_key: headers["Idempotency-Key"] = idempotency_key
        last = None
        for attempt in range(settings.tms_max_retries):
            await self.limiter.wait()
            try:
                response = await self.client.request(method, self.base + path, headers=headers, json=json, params=params)
                if response.status_code == 429:
                    delay = float(response.headers.get("Retry-After", min(2 ** attempt, 30)))
                    await asyncio.sleep(delay); continue
                if response.status_code >= 500:
                    await asyncio.sleep(min(2 ** attempt + random.random(), 15)); continue
                response.raise_for_status()
                if not response.content: return {}
                return response.json()
            except (httpx.TimeoutException, httpx.NetworkError, httpx.HTTPStatusError) as exc:
                last = exc
                if isinstance(exc, httpx.HTTPStatusError) and exc.response.status_code < 500:
                    raise
                await asyncio.sleep(min(2 ** attempt + random.random(), 15))
        raise RuntimeError(f"TMS request failed after retries: {type(last).__name__ if last else 'unknown'}")
    async def get_ndr_page(self, page=1, per_page=50, status="open"):
        return await self.request("GET", "/v1/ndr", params={"status": status, "page": page, "per_page": per_page})
    async def all_ndrs(self, status="open"):
        page, rows = 1, []
        while page:
            data = await self.get_ndr_page(page=page, status=status)
            items = data.get("items", data.get("ndrs", data.get("data", [])))
            if isinstance(items, list): rows.extend(items)
            page = data.get("next_page")
        return rows
    async def shipment(self, awb): return await self.request("GET", f"/v1/shipments/{awb}")
    async def write(self, awb, action, payload, key):
        return await self.request("POST", f"/v1/shipments/{awb}/{action}", json=payload, idempotency_key=key)
    async def pincode(self, code): return await self.request("GET", f"/v1/pincodes/{code}")
