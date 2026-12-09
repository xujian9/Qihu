from fastapi import APIRouter, Request, Response
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.core.errors import Problem, forbidden, missing
from app.dependencies.security import (
    COOKIE,
    DB,
    Actor,
    create_session,
    dummy_hash,
    password_hash,
    rate_limit,
    redis_call,
    unauthorized,
)
from app.models.entities import User
from app.repositories.ownership import accessible_elders, audit
from app.schemas.contracts import Account, DemoSwitch, Login, Register

router = APIRouter(prefix="/auth", tags=["认证"])


def account(db: DB, user: User, *, demo_switch: bool = False) -> Account:
    elder = db.scalars(accessible_elders(user).limit(1)).first()
    return Account(
        id=user.id, name=user.display_name, role=user.role, elderId=elder.id if elder else None, demoSwitch=demo_switch
    )


def can_switch(user: User, aliases: dict[str, str]) -> bool:
    return (
        user.role in {"family", "elder"}
        and aliases.get(user.role) == user.username
        and {"family", "elder"} <= aliases.keys()
    )


@router.post("/register", status_code=201, response_model=Account)
def register(body: Register, request: Request, db: DB):
    rate_limit(request, "register", 12)
    user = User(
        username=body.username.lower(),
        display_name=body.name,
        role=body.role,
        password_hash=password_hash.hash(body.password),
    )
    db.add(user)
    try:
        db.flush()
        audit(db, user, None, "account.register", user.id)
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise Problem(409, "username_in_use", "该账号名称已被使用。") from exc
    return account(db, user)


@router.post("/login", response_model=Account)
def login(body: Login, request: Request, response: Response, db: DB):
    rate_limit(request, "login", 30)
    username = body.username.lower()
    credential = db.scalar(select(User).where(User.username == username))
    valid = password_hash.verify(body.password, credential.password_hash if credential else dummy_hash)
    if not valid or not credential or not credential.enabled:
        raise Problem(401, "invalid_credentials", "账号、密码或所选身份不正确。")
    user = credential
    # Only the loopback test launcher injects aliases for its existing fictional accounts.
    test_aliases = getattr(request.app.state, "local_test_login_aliases", {})
    if username == "admin" and body.role in test_aliases:
        user = db.scalar(select(User).where(User.username == test_aliases[body.role], User.role == body.role))
    if not user or not user.enabled or (body.role and body.role != user.role):
        raise Problem(401, "invalid_credentials", "账号、密码或所选身份不正确。")
    demo_switch = username == "admin" and body.role == user.role and can_switch(user, test_aliases)
    create_session(request, response, user, demo_switch=demo_switch)
    audit(db, user, None, "account.login")
    db.commit()
    return account(db, user, demo_switch=demo_switch)


@router.get("/me", response_model=Account)
def me(request: Request, db: DB, user: Actor):
    aliases = getattr(request.app.state, "local_test_login_aliases", {})
    return account(db, user, demo_switch=request.state.demo_switch and can_switch(user, aliases))


@router.post("/demo-switch", response_model=Account)
def demo_switch(body: DemoSwitch, request: Request, response: Response, db: DB, user: Actor):
    aliases = getattr(request.app.state, "local_test_login_aliases", {})
    if not aliases:
        raise missing()
    if not request.state.demo_switch or not can_switch(user, aliases):
        raise forbidden("请使用本机统一测试账号登录后再切换。")
    if body.role == user.role:
        return account(db, user, demo_switch=True)
    target = db.scalar(select(User).where(User.username == aliases[body.role], User.role == body.role))
    if not target or not target.enabled:
        raise forbidden("要切换的测试身份暂不可用。")
    if not redis_call(request.app.state.cache.delete, f"qihu:session:{request.state.sid}"):
        raise unauthorized()
    create_session(request, response, target, demo_switch=True)
    audit(db, user, None, "account.demo_switch", target.id)
    db.commit()
    return account(db, target, demo_switch=True)


@router.post("/logout", status_code=204)
def logout(request: Request, response: Response, db: DB, user: Actor):
    redis_call(request.app.state.cache.delete, f"qihu:session:{request.state.sid}")
    response.delete_cookie(
        COOKIE, path="/api/v1", httponly=True, secure=request.app.state.settings.cookie_secure, samesite="lax"
    )
    audit(db, user, None, "account.logout")
    db.commit()
