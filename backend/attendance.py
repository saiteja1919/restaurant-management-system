from datetime import UTC, date, datetime
from os import getenv
from typing import Annotated
from zoneinfo import ZoneInfo

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, with_config
from sqlalchemy import CheckConstraint, Engine, ForeignKey, select
from sqlalchemy.orm import Mapped, Session, mapped_column
from typing_extensions import TypedDict

from database import SQLITE_INTEGER_MAX, Base, lock_sqlite_writer
from restaurants import RestaurantMenuRepository


_Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
_Id = Annotated[int, Field(strict=True, ge=1, le=SQLITE_INTEGER_MAX)]


class RosterInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: _Name
    restaurant_id: _Id


@with_config(ConfigDict(extra="forbid"))
class RosterUpdate(TypedDict, total=False):
    name: _Name
    deactivate: bool


class RosterMember(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    restaurant_id: int
    name: str
    started_on: date
    ended_on: date | None


class AttendanceNotFound(LookupError):
    pass


class _RosterRow(Base):
    __tablename__ = "attendance_roster"
    __table_args__ = (CheckConstraint("ended_on >= started_on", name="ck_attendance_roster_dates"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    restaurant_id: Mapped[int] = mapped_column(ForeignKey("restaurants.id"), index=True)
    name: Mapped[str]
    started_on: Mapped[date]
    ended_on: Mapped[date | None]


def utc_now() -> datetime:
    return datetime.now(UTC)


class AttendanceRepository:
    def __init__(self, engine: Engine) -> None:
        self._engine = engine
        self._time_zone = ZoneInfo(getenv("ATTENDANCE_TIME_ZONE", "Asia/Kolkata"))

    def list_roster(self) -> list[RosterMember]:
        with Session(self._engine) as session:
            rows = session.scalars(select(_RosterRow).order_by(_RosterRow.name, _RosterRow.id))
            return [RosterMember.model_validate(row) for row in rows]

    def add_member(self, entry: RosterInput) -> RosterMember:
        with Session(self._engine) as session, session.begin():
            lock_sqlite_writer(session)
            if RestaurantMenuRepository.lock_restaurant(session, entry.restaurant_id) is None:
                raise AttendanceNotFound("Restaurant not found")
            row = _RosterRow(**entry.model_dump(), started_on=utc_now().astimezone(self._time_zone).date())
            session.add(row)
            session.flush()
            return RosterMember.model_validate(row)

    def update_member(self, member_id: int, changes: RosterUpdate) -> RosterMember:
        with Session(self._engine) as session, session.begin():
            lock_sqlite_writer(session)
            row = session.get(_RosterRow, member_id, with_for_update=True)
            if row is None:
                raise AttendanceNotFound("Roster member not found")
            if "name" in changes:
                row.name = changes["name"]
            if changes.get("deactivate") and row.ended_on is None:
                row.ended_on = max(row.started_on, utc_now().astimezone(self._time_zone).date())
            return RosterMember.model_validate(row)
