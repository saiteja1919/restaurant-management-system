from datetime import UTC, datetime
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, BeforeValidator, ConfigDict, Field, StringConstraints, ValidationInfo, field_validator
from sqlalchemy import JSON, BigInteger, CheckConstraint, DateTime, Engine, ForeignKey, Select, Text, func, inspect, or_, select, update
from sqlalchemy.orm import Mapped, Session, mapped_column

from database import SQLITE_INTEGER_MAX, Base, lock_sqlite_writer
from money import RupeeAmount, format_rupees, rupees_to_paise
from users import Role, User, UserRepository


ExpenseStatus = Literal["in_review", "approved", "reimbursed", "rejected"]


def _assume_utc(value: datetime) -> datetime:
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value


_Timestamp = Annotated[datetime, AfterValidator(_assume_utc)]


def _trim_note(value: object) -> object:
    return (value.strip() or None) if isinstance(value, str) else value


_NoteText = Annotated[str, StringConstraints(max_length=1000)]
_OptionalNote = Annotated[_NoteText | None, BeforeValidator(_trim_note)]


class ExpenseReportInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    restaurant_id: Annotated[int, Field(strict=True, gt=0, le=SQLITE_INTEGER_MAX)]
    label: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
    amount: RupeeAmount
    description: _OptionalNote = None


    @field_validator("amount")
    @classmethod
    def validate_amount(cls, amount: str) -> str:
        if not 0 < rupees_to_paise(amount) <= SQLITE_INTEGER_MAX:
            raise ValueError("Enter a positive expense amount within the supported range")
        return amount


class ExpenseStatusUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: Literal["approved", "reimbursed", "rejected"]
    rejection_reason: _OptionalNote = None

    @field_validator("rejection_reason")
    @classmethod
    def validate_rejection_reason(cls, reason: str | None, info: ValidationInfo) -> str | None:
        if reason is not None and info.data.get("status") != "rejected":
            raise ValueError("A rejection reason can only be saved when rejecting an expense")
        return reason


class ExpenseEdit(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    actor_user_id: int
    actor_name: str
    edited_at: _Timestamp
    changes: dict[str, list[str | None]]


class ExpenseReport(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    restaurant_id: int
    label: str
    description: str | None
    history: list[ExpenseEdit] = Field(default_factory=list)
    amount: str
    status: ExpenseStatus
    submitted_by_user_id: int
    submitted_by: str | None = None
    submitted_at: _Timestamp
    approved_by_user_id: int | None
    approved_by: str | None = None
    approved_at: _Timestamp | None
    rejected_by_user_id: int | None
    rejected_by: str | None = None
    rejected_at: _Timestamp | None
    rejection_reason: str | None
    reimbursed_by_user_id: int | None
    reimbursed_by: str | None = None
    reimbursed_at: _Timestamp | None


class ExpenseReportPage(BaseModel):
    reports: list[ExpenseReport]
    has_more: bool


class ExpenseReportNotFound(LookupError):
    pass


class ExpenseStatusConflict(ValueError):
    pass


class _ExpenseReportRow(Base):
    __tablename__ = "expense_reports"
    __table_args__ = (
        CheckConstraint("amount_paise > 0", name="ck_expense_amount_positive"),
        CheckConstraint("status IN ('in_review', 'approved', 'reimbursed')", name="ck_expense_status"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    restaurant_id: Mapped[int] = mapped_column(ForeignKey("restaurants.id"))
    label: Mapped[str]
    description: Mapped[str | None] = mapped_column(Text)
    amount_paise: Mapped[int] = mapped_column(BigInteger)
    stored_status: Mapped[str] = mapped_column("status", default="in_review")
    submitted_by_user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    submitted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    approved_by_user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    rejected_by_user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    rejected_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    rejection_reason: Mapped[str | None] = mapped_column(Text)
    reimbursed_by_user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    reimbursed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    @property
    def amount(self) -> str:
        return format_rupees(self.amount_paise)

    @property
    def status(self) -> str:
        return "rejected" if self.rejected_at is not None else self.stored_status


class _ExpenseEditRow(Base):
    __tablename__ = "expense_edits"
    id: Mapped[int] = mapped_column(primary_key=True)
    expense_id: Mapped[int] = mapped_column(ForeignKey("expense_reports.id"), index=True)
    actor_user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    actor_name: Mapped[str]
    edited_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    changes: Mapped[dict] = mapped_column(JSON)


def migrate_expense_reports(engine: Engine) -> None:
    """Add optional expense and rejection details to existing databases."""
    with Session(engine) as session, session.begin():
        lock_sqlite_writer(session)
        connection = session.connection()
        columns = {column["name"] for column in inspect(connection).get_columns("expense_reports")}
        postgres = engine.dialect.name == "postgresql"
        add = "ADD COLUMN IF NOT EXISTS" if postgres else "ADD COLUMN"
        if "rejected_by_user_id" not in columns:
            connection.exec_driver_sql(f"ALTER TABLE expense_reports {add} rejected_by_user_id INTEGER REFERENCES users(id)")
        if "rejected_at" not in columns:
            timestamp = "TIMESTAMP WITH TIME ZONE" if postgres else "DATETIME"
            connection.exec_driver_sql(f"ALTER TABLE expense_reports {add} rejected_at {timestamp}")
        if "description" not in columns:
            connection.exec_driver_sql(f"ALTER TABLE expense_reports {add} description TEXT")
        if "rejection_reason" not in columns:
            connection.exec_driver_sql(f"ALTER TABLE expense_reports {add} rejection_reason TEXT")


class ExpenseRepository:
    def __init__(self, engine: Engine, users: UserRepository) -> None:
        self._engine = engine
        self._users = users


    def _reports_with_names(self, reports: list[ExpenseReport]) -> list[ExpenseReport]:
        with Session(self._engine) as session:
            edits = session.scalars(select(_ExpenseEditRow).where(
                _ExpenseEditRow.expense_id.in_([report.id for report in reports])
            ).order_by(_ExpenseEditRow.id)).all()
            by_report: dict[int, list[ExpenseEdit]] = {}
            for edit in edits:
                by_report.setdefault(edit.expense_id, []).append(ExpenseEdit.model_validate(edit))
        for report in reports:
            report.history = by_report.get(report.id, [])
        ids = {
            user_id for report in reports
            for user_id in (report.submitted_by_user_id, report.approved_by_user_id, report.reimbursed_by_user_id, report.rejected_by_user_id)
            if user_id is not None
        }
        if not ids:
            return reports
        names = self._users.get_names(ids)
        for report in reports:
            report.submitted_by = names.get(report.submitted_by_user_id)
            if report.approved_by_user_id is not None:
                report.approved_by = names.get(report.approved_by_user_id)
            if report.reimbursed_by_user_id is not None:
                report.reimbursed_by = names.get(report.reimbursed_by_user_id)
            if report.rejected_by_user_id is not None:
                report.rejected_by = names.get(report.rejected_by_user_id)
        return reports

    def create(self, expense: ExpenseReportInput, user: User) -> ExpenseReport:
        row = _ExpenseReportRow(
            restaurant_id=expense.restaurant_id,
            label=expense.label,
            description=expense.description,
            amount_paise=rupees_to_paise(expense.amount),
            submitted_by_user_id=user.id,
            submitted_at=datetime.now(UTC),
        )
        with Session(self._engine) as session, session.begin():
            session.add(row)
            session.flush()
            report = ExpenseReport.model_validate(row)
        report.submitted_by = user.name
        return report


    @staticmethod
    def _visible_reports(user: User):
        query = select(_ExpenseReportRow)
        if user.role != Role.ADMIN:
            query = query.where(_ExpenseReportRow.submitted_by_user_id == user.id)
        return query

    @staticmethod
    def _filter_reports(
        query: Select, restaurant_id: int | None, date_from: datetime | None, date_before: datetime | None,
    ) -> Select:
        recorded_at = func.coalesce(_ExpenseReportRow.reimbursed_at, _ExpenseReportRow.submitted_at)
        if restaurant_id is not None:
            query = query.where(_ExpenseReportRow.restaurant_id == restaurant_id)
        if date_from is not None:
            query = query.where(recorded_at >= date_from)
        if date_before is not None:
            query = query.where(recorded_at < date_before)
        return query

    def list_reports(
        self,
        user: User,
        restaurant_id: int | None,
        page: int,
        limit: int,
        *,
        status: ExpenseStatus | None = None,
        date_from: datetime | None = None,
        date_before: datetime | None = None,
        search: str | None = None,
        min_paise: int | None = None,
        max_paise: int | None = None,
        submitted_by_user_id: int | None = None,
    ) -> ExpenseReportPage:
        query = self._filter_reports(self._visible_reports(user), restaurant_id, date_from, date_before)
        if status == "rejected":
            query = query.where(_ExpenseReportRow.rejected_at.is_not(None))
        elif status is not None:
            query = query.where(_ExpenseReportRow.stored_status == status, _ExpenseReportRow.rejected_at.is_(None))
        if search:
            pattern = f"%{search.strip()}%"
            query = query.where(or_(_ExpenseReportRow.label.ilike(pattern), _ExpenseReportRow.description.ilike(pattern)))
        if min_paise is not None:
            query = query.where(_ExpenseReportRow.amount_paise >= min_paise)
        if max_paise is not None:
            query = query.where(_ExpenseReportRow.amount_paise <= max_paise)
        if submitted_by_user_id is not None:
            query = query.where(_ExpenseReportRow.submitted_by_user_id == submitted_by_user_id)
        query = query.order_by(_ExpenseReportRow.id.desc()).offset((page - 1) * limit).limit(limit + 1)
        with Session(self._engine) as session:
            rows = session.scalars(query).all()
            reports = [ExpenseReport.model_validate(row) for row in rows[:limit]]
        return ExpenseReportPage(reports=self._reports_with_names(reports), has_more=len(rows) > limit)

    def get_report(self, report_id: int, user: User) -> ExpenseReport:
        with Session(self._engine) as session:
            row = session.scalar(self._visible_reports(user).where(_ExpenseReportRow.id == report_id))
            if row is None:
                raise ExpenseReportNotFound("Expense report not found")
            report = ExpenseReport.model_validate(row)
        return self._reports_with_names([report])[0]

    def change_status(self, report_id: int, change: ExpenseStatusUpdate, user: User) -> ExpenseReport:
        now = datetime.now(UTC)
        if change.status == "approved":
            previous = "in_review"
            changes = {"stored_status": "approved", "approved_by_user_id": user.id, "approved_at": now}
            invalid = "Only reports in review can be approved"
        elif change.status == "rejected":
            previous = "in_review"
            changes = {"rejected_by_user_id": user.id, "rejected_at": now, "rejection_reason": change.rejection_reason}
            invalid = "Only reports in review can be rejected"
        else:
            previous = "approved"
            changes = {"stored_status": "reimbursed", "reimbursed_by_user_id": user.id, "reimbursed_at": now}
            invalid = "Only approved reports can be marked reimbursed"

        # Check the current status in the update so concurrent requests can advance it only once.
        command = (
            update(_ExpenseReportRow)
            .where(
                _ExpenseReportRow.id == report_id,
                _ExpenseReportRow.stored_status == previous,
                _ExpenseReportRow.rejected_at.is_(None),
            )
            .values(**changes)
            .returning(_ExpenseReportRow)
        )
        with Session(self._engine) as session, session.begin():
            row = session.scalar(command)
            if row is None:
                if session.get(_ExpenseReportRow, report_id) is None:
                    raise ExpenseReportNotFound("Expense report not found")
                raise ExpenseStatusConflict(invalid)
            report = ExpenseReport.model_validate(row)
        return self._reports_with_names([report])[0]

    def resubmit(self, report_id: int, expense: ExpenseReportInput, user: User) -> ExpenseReport:
        with Session(self._engine) as session, session.begin():
            lock_sqlite_writer(session)
            row = session.scalar(self._visible_reports(user).where(
                _ExpenseReportRow.id == report_id,
            ).with_for_update())
            if row is None:
                raise ExpenseReportNotFound("Expense report not found")
            if row.status not in ("rejected", "in_review"):
                raise ExpenseStatusConflict("Only in-review or rejected expenses can be edited")
            before = self._snapshot(row)
            row.restaurant_id = expense.restaurant_id
            row.label = expense.label
            row.description = expense.description
            row.amount_paise = rupees_to_paise(expense.amount)
            row.rejected_at = None
            row.rejected_by_user_id = None
            row.rejection_reason = None
            after = self._snapshot(row)
            changes = {key: [before[key], value] for key, value in after.items() if before[key] != value}
            if changes:
                session.add(_ExpenseEditRow(expense_id=row.id, actor_user_id=user.id, actor_name=user.name,
                    edited_at=datetime.now(UTC), changes=changes))
            session.flush()
            report = ExpenseReport.model_validate(row)
        return self._reports_with_names([report])[0]

    @staticmethod
    def _snapshot(row: _ExpenseReportRow) -> dict[str, str | None]:
        return {"restaurant_id": str(row.restaurant_id), "label": row.label, "description": row.description,
                "amount": row.amount, "status": row.status,
                "rejection_reason": row.rejection_reason}


    def reimbursed_total_paise(
        self, restaurant_id: int | None, *, date_from: datetime | None = None, date_before: datetime | None = None,
    ) -> int:
        query = select(_ExpenseReportRow.amount_paise).where(_ExpenseReportRow.stored_status == "reimbursed")
        query = self._filter_reports(query, restaurant_id, date_from, date_before)
        with Session(self._engine) as session:
            return sum(session.scalars(query.execution_options(yield_per=256)))
