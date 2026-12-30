from calendar import monthrange
from datetime import UTC, date, datetime, time, timedelta
from enum import StrEnum
from os import getenv
from typing import Annotated
from zoneinfo import ZoneInfo

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, with_config
from sqlalchemy import CheckConstraint, DateTime, Engine, ForeignKey, UniqueConstraint, inspect, or_, select
from sqlalchemy.orm import Mapped, Session, mapped_column, relationship, selectinload
from typing_extensions import TypedDict

from database import SQLITE_INTEGER_MAX, Base, lock_sqlite_writer
from restaurants import Restaurant, RestaurantMenuRepository
from users import User


_Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
_Id = Annotated[int, Field(strict=True, ge=1, le=SQLITE_INTEGER_MAX)]
_LocalTime = Annotated[str, StringConstraints(pattern=r"^(?:[01]\d|2[0-3]):[0-5]\d(?::[0-5]\d)?$")]
_Reason = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]
_WorkMinutes = Annotated[int, Field(strict=True, ge=1, le=1440)]


class RosterInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: _Name
    restaurant_id: _Id
    normal_work_minutes: _WorkMinutes = 660


@with_config(ConfigDict(extra="forbid"))
class RosterUpdate(TypedDict, total=False):
    name: _Name
    deactivate: bool
    normal_work_minutes: _WorkMinutes
    effective_from: date


class WorkSchedule(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    effective_from: date
    normal_work_minutes: int


class RosterMember(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    restaurant_id: int
    name: str
    started_on: date
    ended_on: date | None
    normal_work_minutes: int
    work_schedules: list[WorkSchedule]
    schedule_change_from: date


class AttendanceNotFound(LookupError):
    pass


class AttendanceConflict(ValueError):
    pass


class AttendanceInvalid(ValueError):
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
    can_record: bool = True


class AttendanceDay(BaseModel):
    restaurant_id: int | None
    restaurants: list[Restaurant] = Field(default_factory=list)
    day: date
    today: date
    time_zone: str
    can_record: bool
    entries: list[AttendanceEntry]


class ReportPeriod(StrEnum):
    DAY = "day"
    WEEK = "week"
    MONTH = "month"


class AttendanceReportDay(BaseModel):
    day: date
    normal_work_minutes: int
    worked_seconds: int
    overtime_seconds: int
    incomplete: bool
    has_punches: bool


class AttendanceReportTotals(BaseModel):
    days_worked: int = 0
    worked_seconds: int = 0
    overtime_seconds: int = 0
    incomplete_days: int = 0


class AttendancePersonReport(AttendanceReportTotals):
    member: RosterMember
    days: list[AttendanceReportDay]


class AttendanceReport(BaseModel):
    restaurant_id: int | None
    restaurants: list[Restaurant] = Field(default_factory=list)
    period: ReportPeriod
    day: date
    date_from: date
    date_to: date
    today: date
    time_zone: str
    members: list[RosterMember]
    entries: list[AttendancePersonReport]
    totals: AttendanceReportTotals


class _RosterRow(Base):
    __tablename__ = "attendance_roster"
    __table_args__ = (
        CheckConstraint("ended_on >= started_on", name="ck_attendance_roster_dates"),
        CheckConstraint("normal_work_minutes BETWEEN 1 AND 1440", name="ck_attendance_work_minutes"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    restaurant_id: Mapped[int] = mapped_column(ForeignKey("restaurants.id"), index=True)
    name: Mapped[str]
    started_on: Mapped[date]
    ended_on: Mapped[date | None]
    normal_work_minutes: Mapped[int] = mapped_column(default=660, server_default="660")
    work_schedules: Mapped[list["_WorkScheduleRow"]] = relationship(
        order_by="_WorkScheduleRow.effective_from", lazy="selectin",
    )


class _WorkScheduleRow(Base):
    __tablename__ = "attendance_work_schedules"
    __table_args__ = (
        UniqueConstraint("member_id", "effective_from", name="uq_attendance_work_schedule"),
        CheckConstraint("normal_work_minutes BETWEEN 1 AND 1440", name="ck_attendance_schedule_minutes"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    member_id: Mapped[int] = mapped_column(ForeignKey("attendance_roster.id"))
    effective_from: Mapped[date]
    normal_work_minutes: Mapped[int]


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


def migrate_attendance_work_hours(engine: Engine) -> None:
    """Backfill the standard assignment without touching punches or their history."""
    with Session(engine) as session, session.begin():
        lock_sqlite_writer(session)
        connection = session.connection()
        columns = {column["name"] for column in inspect(connection).get_columns("attendance_roster")}
        if "normal_work_minutes" not in columns:
            connection.exec_driver_sql(
                "ALTER TABLE attendance_roster ADD COLUMN normal_work_minutes INTEGER NOT NULL DEFAULT 660"
            )


def _schedule_minutes(member: _RosterRow, day: date) -> int:
    minutes = member.normal_work_minutes
    for schedule in sorted(member.work_schedules, key=lambda item: item.effective_from):
        if schedule.effective_from <= day:
            minutes = schedule.normal_work_minutes
    return minutes


def _to_member(member: _RosterRow, today: date, *, day: date | None = None) -> RosterMember:
    return RosterMember(
        id=member.id, restaurant_id=member.restaurant_id, name=member.name,
        started_on=member.started_on, ended_on=member.ended_on,
        normal_work_minutes=_schedule_minutes(member, day or today),
        work_schedules=[WorkSchedule(effective_from=member.started_on, normal_work_minutes=member.normal_work_minutes)]
        + [WorkSchedule.model_validate(schedule) for schedule in sorted(member.work_schedules, key=lambda item: item.effective_from)],
        schedule_change_from=today + timedelta(days=1),
    )


def _report_dates(day: date, period: ReportPeriod) -> tuple[date, date]:
    try:
        if period == ReportPeriod.WEEK:
            first = day - timedelta(days=day.weekday())
            return first, first + timedelta(days=6)
        if period == ReportPeriod.MONTH:
            return day.replace(day=1), day.replace(day=monthrange(day.year, day.month)[1])
        return day, day
    except (ValueError, OverflowError):
        raise AttendanceInvalid("Choose a report date within the supported calendar range") from None


def _report_day(member: _RosterRow, day: date, punches: list["_PunchRow"]) -> AttendanceReportDay:
    elapsed = timedelta()
    checked_in: datetime | None = None
    for punch in punches:
        if punch.kind == PunchKind.CHECK_IN:
            checked_in = _as_utc(punch.attendance_at)
        elif checked_in is not None:
            elapsed += _as_utc(punch.attendance_at) - checked_in
            checked_in = None
    normal_minutes = _schedule_minutes(member, day)
    # Compare the original duration before truncating fractional seconds for display.
    worked_seconds = elapsed.days * 86400 + elapsed.seconds
    overtime = worked_seconds - normal_minutes * 60 if elapsed > timedelta(minutes=normal_minutes + 60) else 0
    return AttendanceReportDay(
        day=day, normal_work_minutes=normal_minutes, worked_seconds=worked_seconds,
        overtime_seconds=overtime, incomplete=checked_in is not None, has_punches=bool(punches),
    )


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
        today = utc_now().astimezone(self._time_zone).date()
        with Session(self._engine) as session:
            rows = session.scalars(select(_RosterRow).order_by(_RosterRow.name, _RosterRow.id))
            return [_to_member(row, today) for row in rows]

    def add_member(self, entry: RosterInput) -> RosterMember:
        with Session(self._engine) as session, session.begin():
            lock_sqlite_writer(session)
            if RestaurantMenuRepository.lock_restaurant(session, entry.restaurant_id) is None:
                raise AttendanceNotFound("Restaurant not found")
            row = _RosterRow(**entry.model_dump(), started_on=utc_now().astimezone(self._time_zone).date())
            session.add(row)
            session.flush()
            return _to_member(row, utc_now().astimezone(self._time_zone).date())

    def update_member(self, member_id: int, changes: RosterUpdate) -> RosterMember:
        with Session(self._engine) as session, session.begin():
            lock_sqlite_writer(session)
            row = session.get(_RosterRow, member_id, with_for_update=True)
            if row is None:
                raise AttendanceNotFound("Roster member not found")
            today = utc_now().astimezone(self._time_zone).date()
            if "normal_work_minutes" in changes or "effective_from" in changes:
                if "normal_work_minutes" not in changes or "effective_from" not in changes:
                    raise AttendanceInvalid("Supply normal working minutes and an effective date together")
                if changes["effective_from"] <= today:
                    raise AttendanceConflict("Working-hour changes must start after today to preserve attendance history")
                if row.ended_on is not None or changes.get("deactivate"):
                    raise AttendanceConflict("An inactive member cannot receive a new working-hours assignment")
                schedule = next((item for item in row.work_schedules if item.effective_from == changes["effective_from"]), None)
                if schedule is None:
                    row.work_schedules.append(_WorkScheduleRow(
                        effective_from=changes["effective_from"], normal_work_minutes=changes["normal_work_minutes"],
                    ))
                else:
                    schedule.normal_work_minutes = changes["normal_work_minutes"]
            if "name" in changes:
                row.name = changes["name"]
            if changes.get("deactivate") and row.ended_on is None:
                row.ended_on = max(row.started_on, utc_now().astimezone(self._time_zone).date())
            return _to_member(row, today)

    def _scope_restaurants(self, restaurant_id: int | None, restaurant_ids: list[int] | None) -> list[Restaurant]:
        if restaurant_id is not None:
            restaurant = self._restaurants.get_restaurant(restaurant_id, include_archived=True)
            if restaurant is None:
                raise AttendanceNotFound("Restaurant not found")
            return [restaurant]
        allowed = set(restaurant_ids) if restaurant_ids is not None else None
        return [restaurant for restaurant in self._restaurants.list_restaurants(include_archived=True)
                if allowed is None or restaurant.id in allowed]

    def get_day(
        self, restaurant_id: int | None, day: date | None, *, restaurant_ids: list[int] | None = None,
    ) -> AttendanceDay:
        branches = self._scope_restaurants(restaurant_id, restaurant_ids)
        branch_ids = [restaurant.id for restaurant in branches]
        active_ids = {restaurant.id for restaurant in self._restaurants.list_restaurants() if restaurant.id in branch_ids}
        today = utc_now().astimezone(self._time_zone).date()
        day = day or today
        with Session(self._engine) as session:
            roster = (
                select(_RosterRow).where(
                    _RosterRow.restaurant_id.in_(branch_ids),
                    _RosterRow.started_on <= day,
                    or_(_RosterRow.ended_on.is_(None), _RosterRow.ended_on >= day),
                ).order_by(_RosterRow.restaurant_id, _RosterRow.name, _RosterRow.id)
            )
            entries = {
                member.id: AttendanceEntry(
                    member=_to_member(member, today, day=day), punches=[],
                    can_record=member.restaurant_id in active_ids and day <= today,
                )
                for member in session.scalars(roster)
            }
            if entries:
                punches = (
                    select(_PunchRow).join(_RosterRow, _RosterRow.id == _PunchRow.member_id)
                    .where(_RosterRow.restaurant_id.in_(branch_ids), _PunchRow.day == day)
                    .options(selectinload(_PunchRow.corrections)).order_by(_PunchRow.attendance_at)
                )
                for row in session.scalars(punches):
                    entry = entries.get(row.member_id)
                    if entry is not None:
                        entry.punches.append(_to_punch(row))
        return AttendanceDay(
            restaurant_id=restaurant_id, restaurants=branches, day=day, today=today, time_zone=self._time_zone.key,
            can_record=bool(active_ids) and day <= today, entries=list(entries.values()),
        )

    def get_report(
        self, restaurant_id: int | None, period: ReportPeriod = ReportPeriod.DAY, day: date | None = None,
        member_id: int | None = None, *, restaurant_ids: list[int] | None = None,
    ) -> AttendanceReport:
        branches = self._scope_restaurants(restaurant_id, restaurant_ids)
        branch_ids = [restaurant.id for restaurant in branches]
        today = utc_now().astimezone(self._time_zone).date()
        day = day or today
        first, last = _report_dates(day, period)
        with Session(self._engine) as session:
            members = list(session.scalars(select(_RosterRow).where(
                _RosterRow.restaurant_id.in_(branch_ids), _RosterRow.started_on <= last,
                or_(_RosterRow.ended_on.is_(None), _RosterRow.ended_on >= first),
            ).order_by(_RosterRow.restaurant_id, _RosterRow.name, _RosterRow.id)))
            if member_id is not None and not any(member.id == member_id for member in members):
                raise AttendanceNotFound("Roster member not found for this restaurant and period")
            selected = [member for member in members if member_id is None or member.id == member_id]
            grouped: dict[tuple[int, date], list[_PunchRow]] = {}
            if selected:
                punches = session.scalars(select(_PunchRow).where(
                    _PunchRow.member_id.in_([member.id for member in selected]),
                    _PunchRow.day >= first, _PunchRow.day <= min(last, today),
                ).order_by(_PunchRow.member_id, _PunchRow.day, _PunchRow.attendance_at))
                for punch in punches:
                    grouped.setdefault((punch.member_id, punch.day), []).append(punch)
            entries = []
            for member in selected:
                days = []
                current = max(first, member.started_on)
                end = min(last, member.ended_on or last, today)
                while current <= end:
                    days.append(_report_day(member, current, grouped.get((member.id, current), [])))
                    if current == end:
                        break
                    current += timedelta(days=1)
                entries.append(AttendancePersonReport(
                    member=_to_member(member, today), days=days,
                    days_worked=sum(item.worked_seconds > 0 for item in days),
                    worked_seconds=sum(item.worked_seconds for item in days),
                    overtime_seconds=sum(item.overtime_seconds for item in days),
                    incomplete_days=sum(item.incomplete for item in days),
                ))
            return AttendanceReport(
                restaurant_id=restaurant_id, restaurants=branches, period=period, day=day, date_from=first, date_to=last,
                today=today, time_zone=self._time_zone.key,
                members=[_to_member(member, today) for member in members], entries=entries,
                totals=AttendanceReportTotals(**{
                    field: sum(getattr(entry, field) for entry in entries)
                    for field in AttendanceReportTotals.model_fields
                }),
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
