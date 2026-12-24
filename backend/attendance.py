from datetime import UTC, date, datetime, time
from enum import StrEnum
from os import getenv
from typing import Annotated
from zoneinfo import ZoneInfo

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, with_config
from sqlalchemy import CheckConstraint, DateTime, Engine, ForeignKey, UniqueConstraint, or_, select
from sqlalchemy.orm import Mapped, Session, mapped_column, relationship, selectinload
from typing_extensions import TypedDict

from database import SQLITE_INTEGER_MAX, Base, lock_sqlite_writer
from restaurants import RestaurantMenuRepository
from users import User


_Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
_Id = Annotated[int, Field(strict=True, ge=1, le=SQLITE_INTEGER_MAX)]
_LocalTime = Annotated[str, StringConstraints(pattern=r"^(?:[01]\d|2[0-3]):[0-5]\d(?::[0-5]\d)?$")]
_Reason = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]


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


class AttendanceConflict(ValueError):
    pass


class PunchKind(StrEnum):
    CHECK_IN = "check_in"
    CHECK_OUT = "check_out"


class PunchInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    day: date
    kind: PunchKind
    local_time: _LocalTime | None = None


class PunchCorrectionInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    local_time: _LocalTime
    reason: _Reason


class PunchCorrection(BaseModel):
    previous_at: datetime
    corrected_at: datetime
    changed_at: datetime
    changed_by_id: int
    changed_by: str
    reason: str


class Punch(BaseModel):
    id: int
    kind: PunchKind
    attendance_at: datetime
    entered_at: datetime
    entered_by_id: int
    entered_by: str
    missed: bool
    corrections: list[PunchCorrection]


class AttendanceEntry(BaseModel):
    member: RosterMember
    punches: list[Punch]


class AttendanceDay(BaseModel):
    restaurant_id: int
    day: date
    today: date
    time_zone: str
    can_record: bool
    entries: list[AttendanceEntry]


class _RosterRow(Base):
    __tablename__ = "attendance_roster"
    __table_args__ = (CheckConstraint("ended_on >= started_on", name="ck_attendance_roster_dates"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    restaurant_id: Mapped[int] = mapped_column(ForeignKey("restaurants.id"), index=True)
    name: Mapped[str]
    started_on: Mapped[date]
    ended_on: Mapped[date | None]


class _PunchRow(Base):
    __tablename__ = "attendance_punches"
    __table_args__ = (
        CheckConstraint("kind IN ('check_in', 'check_out')", name="ck_attendance_punch_kind"),
        UniqueConstraint("member_id", "day", "attendance_at", name="uq_attendance_punch_time"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    member_id: Mapped[int] = mapped_column(ForeignKey("attendance_roster.id"))
    day: Mapped[date]
    kind: Mapped[str]
    attendance_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    entered_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    entered_by_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    entered_by: Mapped[str]
    missed: Mapped[bool]
    corrections: Mapped[list["_CorrectionRow"]] = relationship(order_by="_CorrectionRow.id")


class _CorrectionRow(Base):
    __tablename__ = "attendance_punch_corrections"

    id: Mapped[int] = mapped_column(primary_key=True)
    punch_id: Mapped[int] = mapped_column(ForeignKey("attendance_punches.id"), index=True)
    previous_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    corrected_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    changed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    changed_by_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    changed_by: Mapped[str]
    reason: Mapped[str]


def utc_now() -> datetime:
    return datetime.now(UTC)


def _as_utc(value: datetime) -> datetime:
    # SQLite returns naive values for timestamp columns. All writes use UTC.
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


def _to_punch(row: _PunchRow) -> Punch:
    return Punch(
        id=row.id,
        kind=PunchKind(row.kind),
        attendance_at=_as_utc(row.attendance_at),
        entered_at=_as_utc(row.entered_at),
        entered_by_id=row.entered_by_id,
        entered_by=row.entered_by,
        missed=row.missed,
        corrections=[
            PunchCorrection(
                previous_at=_as_utc(correction.previous_at),
                corrected_at=_as_utc(correction.corrected_at),
                changed_at=_as_utc(correction.changed_at),
                changed_by_id=correction.changed_by_id,
                changed_by=correction.changed_by,
                reason=correction.reason,
            )
            for correction in row.corrections
        ],
    )


class AttendanceRepository:
    def __init__(self, engine: Engine, restaurants: RestaurantMenuRepository) -> None:
        self._engine = engine
        self._restaurants = restaurants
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

    def get_day(self, restaurant_id: int, day: date | None) -> AttendanceDay:
        active = self._restaurants.get_restaurant(restaurant_id) is not None
        if not active and self._restaurants.get_restaurant(restaurant_id, include_archived=True) is None:
            raise AttendanceNotFound("Restaurant not found")
        today = utc_now().astimezone(self._time_zone).date()
        day = day or today
        with Session(self._engine) as session:
            roster = (
                select(_RosterRow).where(
                    _RosterRow.restaurant_id == restaurant_id,
                    _RosterRow.started_on <= day,
                    or_(_RosterRow.ended_on.is_(None), _RosterRow.ended_on >= day),
                ).order_by(_RosterRow.name, _RosterRow.id)
            )
            entries = {
                member.id: AttendanceEntry(member=RosterMember.model_validate(member), punches=[])
                for member in session.scalars(roster)
            }
            if entries:
                punches = (
                    select(_PunchRow).join(_RosterRow, _RosterRow.id == _PunchRow.member_id)
                    .where(_RosterRow.restaurant_id == restaurant_id, _PunchRow.day == day)
                    .options(selectinload(_PunchRow.corrections)).order_by(_PunchRow.attendance_at)
                )
                for row in session.scalars(punches):
                    entry = entries.get(row.member_id)
                    if entry is not None:
                        entry.punches.append(_to_punch(row))
        return AttendanceDay(
            restaurant_id=restaurant_id, day=day, today=today, time_zone=self._time_zone.key,
            can_record=active and day <= today, entries=list(entries.values()),
        )

    def _attendance_time(self, day: date, local_time: str | None, now: datetime) -> datetime:
        if local_time is None:
            if day != now.astimezone(self._time_zone).date():
                raise AttendanceConflict("Use Add missed punch to enter a time for this date")
            return now
        wall_time = datetime.combine(day, time.fromisoformat(local_time))
        try:
            value = wall_time.replace(tzinfo=self._time_zone).astimezone(UTC)
            falls_on_selected_time = value.astimezone(self._time_zone).replace(tzinfo=None) == wall_time
        except (OverflowError, ValueError):
            falls_on_selected_time = False
        if not falls_on_selected_time:
            raise AttendanceConflict("Enter a valid time for this date")
        if value > now:
            raise AttendanceConflict("A punch cannot be in the future")
        return value

    @staticmethod
    def _lock_member(session: Session, restaurant_id: int, member_id: int) -> _RosterRow:
        row = session.scalar(
            select(_RosterRow).where(_RosterRow.id == member_id, _RosterRow.restaurant_id == restaurant_id).with_for_update()
        )
        if row is None:
            raise AttendanceNotFound("Roster member not found")
        return row

    @staticmethod
    def _validate_sequence(session: Session, candidate: _PunchRow, attendance_at: datetime) -> None:
        punches = session.execute(select(_PunchRow.attendance_at, _PunchRow.kind, _PunchRow.id).where(
            _PunchRow.member_id == candidate.member_id, _PunchRow.day == candidate.day
        ))
        sequence = [(_as_utc(at), kind) for at, kind, punch_id in punches if punch_id != candidate.id]
        sequence.append((attendance_at, candidate.kind))
        sequence.sort()
        previous = None
        for index, (at, kind) in enumerate(sequence):
            if at == previous:
                raise AttendanceConflict("A punch already exists at this time")
            expected = PunchKind.CHECK_OUT if index % 2 else PunchKind.CHECK_IN
            if kind != expected:
                raise AttendanceConflict("Check-ins and checkouts must alternate on the same day")
            previous = at

    def add_punch(self, restaurant_id: int, member_id: int, entry: PunchInput, user: User) -> Punch:
        with Session(self._engine) as session, session.begin():
            lock_sqlite_writer(session)
            if RestaurantMenuRepository.lock_restaurant(session, restaurant_id) is None:
                raise AttendanceNotFound("Active restaurant not found")
            member = self._lock_member(session, restaurant_id, member_id)
            if entry.day < member.started_on or (member.ended_on is not None and entry.day > member.ended_on):
                raise AttendanceConflict("This employee was not on the roster for that date")
            now = utc_now()
            attendance_at = self._attendance_time(entry.day, entry.local_time, now)
            row = _PunchRow(
                member_id=member_id, day=entry.day, kind=entry.kind, attendance_at=attendance_at,
                entered_at=now, entered_by_id=user.id, entered_by=user.name, missed=entry.local_time is not None,
            )
            self._validate_sequence(session, row, attendance_at)
            session.add(row)
            session.flush()
            return _to_punch(row)

    def correct_punch(
        self, restaurant_id: int, member_id: int, punch_id: int, entry: PunchCorrectionInput, user: User,
    ) -> Punch:
        with Session(self._engine) as session, session.begin():
            lock_sqlite_writer(session)
            self._lock_member(session, restaurant_id, member_id)
            row = session.scalar(select(_PunchRow).where(_PunchRow.id == punch_id, _PunchRow.member_id == member_id))
            if row is None:
                raise AttendanceNotFound("Punch not found")
            now = utc_now()
            attendance_at = self._attendance_time(row.day, entry.local_time, now)
            previous_at = _as_utc(row.attendance_at)
            if attendance_at != previous_at:
                self._validate_sequence(session, row, attendance_at)
                row.attendance_at = attendance_at
                row.corrections.append(_CorrectionRow(
                    previous_at=previous_at, corrected_at=attendance_at, changed_at=now,
                    changed_by_id=user.id, changed_by=user.name, reason=entry.reason,
                ))
            return _to_punch(row)
