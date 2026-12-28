from secrets import compare_digest
from uuid import UUID

from redis.asyncio import Redis

from app.config import db_settings

CODE_TTL = 24 * 3600
MAX_CODE_ATTEMPTS = 5


def _client(db: int) -> Redis:
    return Redis(
        host=db_settings.REDIS_HOST,
        port=db_settings.REDIS_PORT,
        password=db_settings.REDIS_PASSWORD,
        db=db,
        decode_responses=True,
    )


_token_blacklist = _client(0)
_shipment_verification_codes = _client(1)


async def add_jti_to_blacklist(jti: str):
    await _token_blacklist.set(jti, "blacklisted", ex=7 * 24 * 3600)


async def is_jti_blacklisted(jti: str) -> bool:
    return bool(await _token_blacklist.exists(jti))


async def add_shipment_verification_code(id: UUID, code: int):
    await _shipment_verification_codes.set(f"code:{id}", code, ex=CODE_TTL)
    await _shipment_verification_codes.delete(f"tries:{id}")


async def count_code_attempt(id: UUID) -> int:
    tries = await _shipment_verification_codes.incr(f"tries:{id}")
    await _shipment_verification_codes.expire(f"tries:{id}", CODE_TTL)
    return tries


async def is_valid_verification_code(id: UUID, code: int) -> bool:
    saved = await _shipment_verification_codes.get(f"code:{id}")
    return isinstance(saved, str) and compare_digest(saved, str(code))


async def delete_shipment_verification_code(id: UUID):
    await _shipment_verification_codes.delete(f"code:{id}", f"tries:{id}")