from contextlib import suppress

from redis.exceptions import RedisError

FIELDS = ("recognized", "empty", "unavailable")


def record_result(cache, elder_id, field):
    key = f"qihu:dialect:quality:{elder_id}"
    with suppress(RedisError):
        cache.pipeline().hincrby(key, field, 1).expire(key, 7 * 86400).execute()
