import asyncio
import hmac
import logging
import os

import httpx
from fastapi import Header, HTTPException

log = logging.getLogger('abzac')


def api_key() -> str:
    value = os.environ.get('INTERNAL_API_KEY', '')
    if len(value) < 16:
        raise RuntimeError('INTERNAL_API_KEY должен содержать не менее 16 символов')
    return value


async def internal_key(x_internal_key: str = Header(default='')):
    if not hmac.compare_digest(x_internal_key, api_key()):
        raise HTTPException(401, 'Неверный межсервисный ключ')


async def post_retry(client: httpx.AsyncClient, url: str, data: dict, attempts: int = 5):
    for attempt in range(attempts):
        try:
            response = await client.post(url, json=data, headers={'X-Internal-Key': api_key()})
            response.raise_for_status()
            return response
        except (httpx.TransportError, httpx.HTTPStatusError) as exc:
            if isinstance(exc, httpx.HTTPStatusError) and exc.response.status_code < 500:
                raise
            if attempt + 1 == attempts:
                raise
            await asyncio.sleep(min(2 ** attempt, 8))
