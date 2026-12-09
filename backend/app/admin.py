from argparse import ArgumentParser
from getpass import getpass

from sqlalchemy.exc import IntegrityError

from app.core.config import get_settings
from app.core.db import make_engine, session_factory
from app.dependencies.security import password_hash
from app.models.entities import User
from app.repositories.ownership import audit
from app.schemas.contracts import Credentials


def main():
    parser = ArgumentParser(description="在本地数据库创建栖护研究管理员。")
    parser.add_argument("username")
    args = parser.parse_args()
    secret = getpass("管理员密码：")
    if secret != getpass("再次输入密码："):
        parser.error("两次输入的密码不同。")
    try:
        credentials = Credentials(username=args.username, password=secret)
    except ValueError:
        parser.error("账号需为 3 到 64 个字符，密码长度为 10 到 128。")
    engine = make_engine(get_settings())
    with session_factory(engine)() as db:
        user = User(
            username=credentials.username.lower(),
            display_name="研究管理员",
            role="admin",
            password_hash=password_hash.hash(credentials.password),
        )
        db.add(user)
        try:
            db.flush()
            audit(db, user, None, "account.admin.create", user.id)
            db.commit()
        except IntegrityError:
            parser.error("该账号名称已被使用。")
    engine.dispose()
    print("研究管理员已创建。")


if __name__ == "__main__":
    main()
