from datetime import UTC, datetime, timedelta
from secrets import token_urlsafe
from typing import Annotated

import jwt
from fastapi import Depends, Request, Response
from fastapi.security import APIKeyCookie
from pwdlib import PasswordHash
from redis.exceptions import RedisError
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.errors import Problem
from app.models.entities import User

DB = Annotated[Session, Depends(get_db)]
COOKIE = "qihu_session"
ISSUER = "qihu-care"
password_hash = PasswordHash.recommended()
dummy_hash = password_hash.hash(token_urlsafe(24))
cookie = APIKeyCookie(name=COOKIE, auto_error=False)


def unauthorized():
    return Problem(401, "unauthenticated", "会话已失效，请重新登录。")


def redis_call(function, *args, **kwargs):
    try:
        return function(*args, **kwargs)
    except RedisError as exc:
        raise Problem(503, "session_unavailable", "会话服务暂不可用。") from exc


def rate_limit(request: Request, action: str, limit: int):
    cache = request.app.state.cache
    ip = request.client.host if request.client else "unknown"
    bucket = int(datetime.now(UTC).timestamp()) // 60
    key = f"qihu:rate:{action}:{ip}:{bucket}"
    batch = cache.pipeline().incr(key).expire(key, 120)
    count, _ = redis_call(batch.execute)
    if count > limit:
        raise Problem(429, "rate_limited", "请求次数过多，请稍后再试。")


def create_session(request: Request, response: Response, user: User, *, demo_switch: bool = False):
    settings = request.app.state.settings
    sid = token_urlsafe(32)
    now = datetime.now(UTC)
    lifetime = timedelta(minutes=settings.session_minutes)
    claims = {"sub": user.id, "jti": sid, "iat": now, "exp": now + lifetime, "iss": ISSUER}
    if demo_switch:
        claims["demo_switch"] = True
    token = jwt.encode(
        claims,
        settings.jwt_secret.get_secret_value(),
        algorithm="HS256",
    )
    redis_call(request.app.state.cache.set, f"qihu:session:{sid}", user.id, ex=int(lifetime.total_seconds()))
    response.set_cookie(
        COOKIE,
        token,
        max_age=int(lifetime.total_seconds()),
        httponly=True,
        secure=settings.cookie_secure,
        samesite="lax",
        path="/api/v1",
    )


def principal(request: Request, db: DB, token: Annotated[str | None, Depends(cookie)]) -> User:
    if not token:
        raise unauthorized()
    try:
        claims = jwt.decode(
            token,
            request.app.state.settings.jwt_secret.get_secret_value(),
            algorithms=["HS256"],
            issuer=ISSUER,
            options={"require": ["sub", "jti", "exp", "iat", "iss"]},
        )
    except jwt.InvalidTokenError as exc:
        raise unauthorized() from exc
    user_id = redis_call(request.app.state.cache.get, f"qihu:session:{claims['jti']}")
    if user_id != claims["sub"]:
        raise unauthorized()
    user = db.get(User, user_id)
    if not user or not user.enabled:
        raise unauthorized()
    request.state.sid = claims["jti"]
    request.state.demo_switch = claims.get("demo_switch") is True
    return user


Actor = Annotated[User, Depends(principal)]
