from datetime import UTC, datetime
from zoneinfo import ZoneInfo

CARE_TZ = ZoneInfo("Asia/Shanghai")


def local_day():
    return datetime.now(CARE_TZ).date()


def local_stamp(value: datetime) -> str:
    return value.replace(tzinfo=UTC).astimezone(CARE_TZ).strftime("%m-%d %H:%M")
