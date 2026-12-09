from alembic import context
from sqlalchemy import URL

from app.core.config import get_settings
from app.core.db import Base, make_engine
from app.models import care_notifications, care_planning, entities  # noqa: F401

settings = get_settings()


def run_offline():
    connection = settings.connection_url
    url = connection.render_as_string(hide_password=False) if isinstance(connection, URL) else connection
    context.configure(url=url, target_metadata=Base.metadata, literal_binds=True, compare_type=True)
    with context.begin_transaction():
        context.run_migrations()


def run_online():
    engine = make_engine(settings)
    with engine.connect() as connection:
        context.configure(connection=connection, target_metadata=Base.metadata, compare_type=True)
        with context.begin_transaction():
            context.run_migrations()
    engine.dispose()


if context.is_offline_mode():
    run_offline()
else:
    run_online()
