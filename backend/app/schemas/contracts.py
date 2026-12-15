from datetime import date, datetime, time
from typing import Annotated, Generic, Literal, TypeVar

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60)]
Title = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
Short = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=36)]
Body = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1500)]
Role = Literal["family", "elder", "admin"]
Kind = Literal["饮水", "用餐", "活动", "日程"]
Severity = Literal["信息", "关注", "优先"]
Category = Literal[
    "家庭成员",
    "生活习惯",
    "个人偏好",
    "家庭故事",
    "家庭信息",
    "个人事实",
    "生活事件",
    "兴趣爱好",
    "跟进事项",
    "纠错记录",
]
T = TypeVar("T")


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Result(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class Page(BaseModel, Generic[T]):
    items: list[T]
    total: int
    page: int
    size: int


class Credentials(Input):
    username: Annotated[str, StringConstraints(strip_whitespace=True, pattern=r"^[a-zA-Z0-9_.-]{3,64}$")]
    password: Annotated[str, StringConstraints(min_length=10, max_length=128)]


class Login(Credentials):
    # Verify existing passwords against their stored hash; enforce creation policy in Register.
    password: Annotated[str, StringConstraints(min_length=1, max_length=128)]
    role: Role | None = None


class Register(Credentials):
    name: Name
    role: Literal["family", "elder"] = "family"


class DemoSwitch(Input):
    role: Literal["family", "elder"]


class Account(Result):
    id: str
    role: Role
    name: str
    elderId: str | None
    demoSwitch: bool = False


class ElderWrite(Input):
    display_name: Name
    age: int | None = Field(default=None, ge=1, le=130)
    birth_date: date | None = None
    home: str = Field(default="居家照护", min_length=1, max_length=120)
    preferences: str = Field(default="", max_length=500)
    care_plan: str = Field(default="", max_length=750)


class ElderRead(ElderWrite, Result):
    id: str
    created_at: datetime


class ElderPatch(Input):
    display_name: Name | None = None
    age: int | None = Field(default=None, ge=1, le=130)
    birth_date: date | None = None
    home: str | None = Field(default=None, min_length=1, max_length=120)
    preferences: str | None = Field(default=None, max_length=500)
    care_plan: str | None = Field(default=None, max_length=750)


class RelationWrite(Input):
    name: Name
    relation: Short
    phone: Annotated[str, StringConstraints(strip_whitespace=True, max_length=32, pattern=r"^[+0-9() .-]*$")] = ""


class RelationRead(RelationWrite, Result):
    id: str
    permission: str
    revoked_at: datetime | None
    linked: bool = False


class ProfileContact(RelationWrite):
    id: str | None = Field(default=None, max_length=36)


class ProfileWrite(ElderWrite):
    contacts: list[ProfileContact] = Field(max_length=50)


class Invite(Input):
    permission: Literal["viewer", "manager", "self"]


class InviteRedeem(Input):
    token: str = Field(min_length=32, max_length=100)


class InviteCode(Result):
    token: str
    expires_at: datetime


class ReminderWrite(Input):
    title: Title
    kind: Kind
    scheduled_time: time
    enabled: bool = True


class ReminderRead(ReminderWrite, Result):
    id: str
    done: bool = False


class ReminderPatch(Input):
    title: Title | None = None
    kind: Kind | None = None
    scheduled_time: time | None = None
    enabled: bool | None = None


class Completion(Input):
    done: bool


class EventWrite(Input):
    title: Title
    detail: Body
    category: Literal["observation", "activity", "safety"] = "observation"
    severity: Severity = "信息"
    activity_minutes: int = Field(default=0, ge=0, le=1440)


class EventRead(EventWrite, Result):
    id: str
    source: str
    created_at: datetime


class Acknowledge(Input):
    resolution: Body


class AlertRead(Result):
    id: str
    status: Literal["pending", "acknowledged"]
    resolution: str
    acknowledged_at: datetime | None
    event: EventRead


class MemoryWrite(Input):
    title: Title
    category: Category
    content: Body


class CandidateWrite(MemoryWrite):
    source_message_id: str | None = Field(default=None, max_length=36)


class MemoryRead(MemoryWrite, Result):
    id: str
    status: str
    created_at: datetime
    source_message_id: str | None = None
    candidate_id: str | None = None
    confirmed_at: datetime | None = None
    revision: int | None = None
    source_kind: str = "manual"
    source_excerpt: str | None = None
    source_at: datetime | None = None


class MemoryShareWrite(Input):
    relation_id: Short
    allow_model: bool = False


class MemorySearch(Input):
    query: Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=300)]
    limit: int = Field(default=5, ge=1, le=10)


class SpeechTurn(Input):
    original: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=300)]
    language: Literal["zh-CN", "zh-HK", "en-US"]
    confirmed: bool
    source: Literal["browser", "server", "unspecified"] = "unspecified"


class PhotoSpeech(Input):
    token: Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{32}$")]
    original: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=300)]
    language: Literal["zh-CN", "zh-HK", "en-US"]
    confirmed: Literal[True]


class PhotoQuestion(Input):
    text: Body
    speech: PhotoSpeech | None = None


class TextTurn(Input):
    text: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=300)]
    propose_memory: bool = False
    allow_model: bool = False
    topic: Literal["companion", "professional"] = "companion"
    previous_question: Annotated[str, StringConstraints(strip_whitespace=True, max_length=300)] = ""
    video_session_id: Annotated[str, StringConstraints(pattern=r"^[a-zA-Z0-9_-]{32}$")] | None = None
    dialect_original: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=300)] | None = None
    speech: SpeechTurn | None = None
    client_turn_id: Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{32}$")] | None = None


class Note(Input):
    text: Body


class ConversationRead(Result):
    id: str
    created_at: datetime


class MessageRead(Result):
    id: str
    role: str
    content: str
    source_type: str
    created_at: datetime


class PhotoPersonWrite(Input):
    name: Name
    relation: Short


class PhotoWrite(Input):
    title: Title
    takenOn: date | None = None
    story: str = Field(default="", max_length=500)
    people: list[PhotoPersonWrite] = Field(default_factory=list, max_length=8)
    confirmed: bool = False
    memoryIds: list[Annotated[str, StringConstraints(max_length=36)]] = Field(default_factory=list, max_length=3)


class PhotoRead(PhotoWrite, Result):
    id: str
    imageUrl: str
    confirmedBy: str | None
    sample: bool = False


class AlbumRead(Result):
    photos: list[PhotoRead]
    homepageId: str | None


class Homepage(Input):
    id: str | None = Field(max_length=36)


class PreferencesWrite(Input):
    retainDays: int | None = Field(default=None, ge=1, le=365)
    email: bool | None = None
    appNotice: bool | None = None
    voice: Literal["温和女声", "沉稳男声"] | None = None
    speechDialect: Literal["", "普通话", "粤语", "四川话"] | None = None
    deletionRequested: bool | None = None


class ConsentWrite(Input):
    speaker: Name
    scope: str = Field(min_length=1, max_length=180)
    expires: date
    speaker_id: str | None = Field(default=None, max_length=36)


class ConsentRequest(ConsentWrite):
    relation_id: Short | None = None


class ConsentRead(ConsentWrite, Result):
    id: str
    status: str


class DeviceWrite(Input):
    name: Name
    kind: Literal["语音", "摄像头", "环境"]
    enabled: bool = False


class DeviceRead(DeviceWrite, Result):
    id: str
    last_seen_at: datetime | None
