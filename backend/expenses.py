import base64
import binascii
from contextlib import contextmanager
from datetime import UTC, datetime
from typing import Annotated, Literal

from fastapi import HTTPException
from pydantic import AfterValidator, BaseModel, BeforeValidator, ConfigDict, Field, StringConstraints, ValidationInfo, field_validator
from sqlalchemy import JSON, BigInteger, CheckConstraint, DateTime, Engine, ForeignKey, LargeBinary, Select, Text, case, delete, func, inspect, or_, select, update
from sqlalchemy.orm import Mapped, Session, mapped_column

from database import SQLITE_INTEGER_MAX, Base, lock_sqlite_writer
from money import RupeeAmount, format_rupees, rupees_to_paise
from users import Role, User, UserRepository
import receipt_storage


SpendMethod = Literal["cash", "card", "upi"]
ExpenseStatus = Literal["in_review", "approved", "reimbursed", "rejected"]


def _assume_utc(value: datetime) -> datetime:
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value


_Timestamp = Annotated[datetime, AfterValidator(_assume_utc)]


def _trim_note(value: object) -> object:
    return (value.strip() or None) if isinstance(value, str) else value


_NoteText = Annotated[str, StringConstraints(max_length=1000)]
_OptionalNote = Annotated[_NoteText | None, BeforeValidator(_trim_note)]


class ReceiptPhotoInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    receipt_photo: Annotated[str | None, StringConstraints(max_length=350000)] = None

    @field_validator("receipt_photo")
    @classmethod
    def validate_receipt(cls, value: str | None) -> str | None:
        if value is None or value == "":
            return value
        if not value.startswith("data:image/jpeg;base64,"):
            raise ValueError("Receipt must be a JPEG photo")
        try:
            data = base64.b64decode(value.split(",", 1)[1], validate=True)
        except (ValueError, binascii.Error):
            raise ValueError("Invalid receipt photo")
        if len(data) > 250000 or not data.startswith(b"\xff\xd8\xff") or not data.endswith(b"\xff\xd9"):
            raise ValueError("Receipt must be a JPEG photo no larger than 250 KB")
        return value


class ExpenseReceiptInput(ReceiptPhotoInput):
    receipt_photo: Annotated[str, StringConstraints(min_length=1, max_length=350000)]


class ExpenseReportInput(ReceiptPhotoInput):
    restaurant_id: Annotated[int, Field(strict=True, gt=0, le=SQLITE_INTEGER_MAX)]
    label: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
    amount: RupeeAmount
    spend_method: SpendMethod
    incurred_by: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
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
    receipt_action: str | None


class ExpenseReport(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    restaurant_id: int
    label: str
    description: str | None
    incurred_by: str | None = None
    history: list[ExpenseEdit] = Field(default_factory=list)
    has_receipt: bool = False
    receipt_error: str | None = None
    amount: str
    spend_method: SpendMethod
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
    incurred_by: Mapped[str | None]
    spend_method: Mapped[str] = mapped_column(
        CheckConstraint("spend_method IN ('cash', 'card', 'upi')", name="ck_expense_spend_method"),
        server_default="cash", nullable=False,
    )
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


class _ExpenseReceiptRow(Base):
    __tablename__ = "expense_receipts"

    expense_id: Mapped[int] = mapped_column(ForeignKey("expense_reports.id"), primary_key=True)
    image: Mapped[bytes | None] = mapped_column(LargeBinary)
    asset_id: Mapped[str | None]
    public_id: Mapped[str | None]
    secure_url: Mapped[str | None]
    image_format: Mapped[str | None]
    size_bytes: Mapped[int | None]
    uploaded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class _ReceiptDeletionRow(Base):
    __tablename__ = "expense_receipt_deletions"
    public_id: Mapped[str] = mapped_column(primary_key=True)
    queued_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class _ExpenseEditRow(Base):
    __tablename__ = "expense_edits"
    id: Mapped[int] = mapped_column(primary_key=True)
    expense_id: Mapped[int] = mapped_column(ForeignKey("expense_reports.id"), index=True)
    actor_user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    actor_name: Mapped[str]
    edited_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    changes: Mapped[dict] = mapped_column(JSON)
    receipt_action: Mapped[str | None]


def migrate_expense_reports(engine: Engine) -> None:
    """Add expense methods/details and receipt storage to existing databases."""
    with Session(engine) as session, session.begin():
        lock_sqlite_writer(session)
        connection = session.connection()
        columns = {column["name"] for column in inspect(connection).get_columns("expense_reports")}
        postgres = engine.dialect.name == "postgresql"
        add = "ADD COLUMN IF NOT EXISTS" if postgres else "ADD COLUMN"
        if "spend_method" not in columns:
            connection.exec_driver_sql(
                f"ALTER TABLE expense_reports {add} spend_method VARCHAR NOT NULL DEFAULT 'cash' "
                "CONSTRAINT ck_expense_spend_method CHECK (spend_method IN ('cash', 'card', 'upi'))"
            )
        if "incurred_by" not in columns:
            connection.exec_driver_sql(f"ALTER TABLE expense_reports {add} incurred_by VARCHAR(200)")
        if "rejected_by_user_id" not in columns:
            connection.exec_driver_sql(f"ALTER TABLE expense_reports {add} rejected_by_user_id INTEGER REFERENCES users(id)")
        if "rejected_at" not in columns:
            timestamp = "TIMESTAMP WITH TIME ZONE" if postgres else "DATETIME"
            connection.exec_driver_sql(f"ALTER TABLE expense_reports {add} rejected_at {timestamp}")
        if "description" not in columns:
            connection.exec_driver_sql(f"ALTER TABLE expense_reports {add} description TEXT")
        if "rejection_reason" not in columns:
            connection.exec_driver_sql(f"ALTER TABLE expense_reports {add} rejection_reason TEXT")
        edit_columns = {column["name"] for column in inspect(connection).get_columns("expense_edits")}
        if "receipt_action" not in edit_columns:
            connection.exec_driver_sql(f"ALTER TABLE expense_edits {add} receipt_action VARCHAR")

    # Older development databases kept binary receipt bytes. Preserve them until
    # the explicit migration command has uploaded and cleared each photo.
    with engine.begin() as connection:
        receipt_columns = {c["name"]: c for c in inspect(connection).get_columns("expense_receipts")}
        for name, kind in (("asset_id", "VARCHAR"), ("public_id", "VARCHAR"), ("secure_url", "VARCHAR"),
                           ("image_format", "VARCHAR"), ("size_bytes", "INTEGER")):
            if name not in receipt_columns:
                connection.exec_driver_sql(f"ALTER TABLE expense_receipts {add} {name} {kind}")
        if not receipt_columns["image"]["nullable"]:
            if postgres:
                connection.exec_driver_sql("ALTER TABLE expense_receipts ALTER COLUMN image DROP NOT NULL")
            else:
                connection.exec_driver_sql("CREATE TABLE expense_receipts_v2 (expense_id INTEGER PRIMARY KEY REFERENCES expense_reports(id), image BLOB, uploaded_at DATETIME NOT NULL, asset_id VARCHAR, public_id VARCHAR, secure_url VARCHAR, image_format VARCHAR, size_bytes INTEGER)")
                connection.exec_driver_sql("INSERT INTO expense_receipts_v2 SELECT expense_id,image,uploaded_at,asset_id,public_id,secure_url,image_format,size_bytes FROM expense_receipts")
                connection.exec_driver_sql("DROP TABLE expense_receipts")
                connection.exec_driver_sql("ALTER TABLE expense_receipts_v2 RENAME TO expense_receipts")


class ExpenseRepository:
    def __init__(self, engine: Engine, users: UserRepository) -> None:
        self._engine = engine
        self._users = users

    @contextmanager
    def _receipt_transaction(self):
        session = Session(self._engine)
        try:
            with session.begin():
                yield session
        except Exception:
            uploaded = session.info.get("new_receipt_assets", [])
            session.close()
            if uploaded:
                with Session(self._engine) as cleanup, cleanup.begin():
                    for public_id in uploaded:
                        cleanup.merge(_ReceiptDeletionRow(public_id=public_id, queued_at=datetime.now(UTC)))
                self.retry_receipt_deletions()
            raise
        finally:
            session.close()

    def _reports_with_names(self, reports: list[ExpenseReport]) -> list[ExpenseReport]:
        with Session(self._engine) as session:
            attached = set(session.scalars(select(_ExpenseReceiptRow.expense_id).where(
                _ExpenseReceiptRow.expense_id.in_([report.id for report in reports]))))
        with Session(self._engine) as session:
            edits = session.scalars(select(_ExpenseEditRow).where(
                _ExpenseEditRow.expense_id.in_([report.id for report in reports])
            ).order_by(_ExpenseEditRow.id)).all()
            by_report: dict[int, list[ExpenseEdit]] = {}
            for edit in edits:
                by_report.setdefault(edit.expense_id, []).append(ExpenseEdit.model_validate(edit))
        for report in reports:
            report.history = by_report.get(report.id, [])
            report.has_receipt = report.id in attached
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
            incurred_by=expense.incurred_by,
            spend_method=expense.spend_method,
            amount_paise=rupees_to_paise(expense.amount),
            submitted_by_user_id=user.id,
            submitted_at=datetime.now(UTC),
        )
        with self._receipt_transaction() as session:
            session.add(row)
            session.flush()
            receipt_error = self._save_receipt(session, row.id, expense.receipt_photo, allow_upload_failure=True)
            report = ExpenseReport.model_validate(row)
            report.receipt_error = receipt_error
        self.retry_receipt_deletions()
        return self._reports_with_names([report])[0]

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
            is_cash = _ExpenseReportRow.spend_method == "cash"
            changes = {
                "stored_status": case((is_cash, "reimbursed"), else_="approved"),
                "approved_by_user_id": user.id, "approved_at": now,
                "reimbursed_by_user_id": case((is_cash, user.id), else_=None),
                "reimbursed_at": case((is_cash, now), else_=None),
            }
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
        with self._receipt_transaction() as session:
            lock_sqlite_writer(session)
            row = session.scalar(self._visible_reports(user).where(
                _ExpenseReportRow.id == report_id,
            ).with_for_update())
            if row is None:
                raise ExpenseReportNotFound("Expense report not found")
            if row.status not in ("rejected", "in_review"):
                raise ExpenseStatusConflict("Only in-review or rejected expenses can be edited")
            before = self._snapshot(row)
            existing_receipt = session.get(_ExpenseReceiptRow, row.id)
            receipt_action = None if expense.receipt_photo is None else (
                "removed" if not expense.receipt_photo else "replaced" if existing_receipt else "added")
            row.restaurant_id = expense.restaurant_id
            row.incurred_by = expense.incurred_by
            row.spend_method = expense.spend_method
            row.label = expense.label
            row.description = expense.description
            row.amount_paise = rupees_to_paise(expense.amount)
            row.rejected_at = None
            row.rejected_by_user_id = None
            row.rejection_reason = None
            receipt_error = self._save_receipt(session, row.id, expense.receipt_photo, allow_upload_failure=True)
            if receipt_error:
                receipt_action = None
            after = self._snapshot(row)
            changes = {key: [before[key], value] for key, value in after.items() if before[key] != value}
            if changes or receipt_action:
                session.add(_ExpenseEditRow(expense_id=row.id, actor_user_id=user.id, actor_name=user.name,
                    edited_at=datetime.now(UTC), changes=changes, receipt_action=receipt_action))
            session.flush()
            report = ExpenseReport.model_validate(row)
            report.receipt_error = receipt_error
        self.retry_receipt_deletions()
        return self._reports_with_names([report])[0]

    @staticmethod
    def _snapshot(row: _ExpenseReportRow) -> dict[str, str | None]:
        return {"restaurant_id": str(row.restaurant_id), "label": row.label, "description": row.description,
                "incurred_by": row.incurred_by, "spend_method": row.spend_method, "amount": row.amount, "status": row.status,
                "rejection_reason": row.rejection_reason}

    @staticmethod
    def _save_receipt(session: Session, report_id: int, photo: str | None, *, allow_upload_failure: bool = False) -> str | None:
        if photo is None:
            return
        # Upload first: a provider failure must not remove the previous asset.
        try:
            asset = receipt_storage.upload(photo) if photo else None
        except HTTPException as error:
            if not allow_upload_failure or error.status_code not in (409, 502):
                raise
            return str(error.detail)
        if asset:
            session.info.setdefault("new_receipt_assets", []).append(asset["public_id"])
        existing = session.get(_ExpenseReceiptRow, report_id)
        if existing is not None:
            if existing.public_id:
                session.merge(_ReceiptDeletionRow(public_id=existing.public_id, queued_at=datetime.now(UTC)))
            session.delete(existing)
            session.flush()
        if asset:
            session.add(_ExpenseReceiptRow(
                expense_id=report_id, image=None, asset_id=asset["asset_id"], public_id=asset["public_id"],
                secure_url=asset["secure_url"], image_format=asset["format"], size_bytes=asset["bytes"],
                uploaded_at=datetime.now(UTC),
            ))

    def upload_receipt(self, report_id: int, photo: str, user: User) -> ExpenseReport:
        with self._receipt_transaction() as session:
            lock_sqlite_writer(session)
            row = session.scalar(self._visible_reports(user).where(
                _ExpenseReportRow.id == report_id,
            ).with_for_update())
            if row is None:
                raise ExpenseReportNotFound("Expense report not found")
            action = "replaced" if session.get(_ExpenseReceiptRow, report_id) else "added"
            self._save_receipt(session, report_id, photo)
            session.add(_ExpenseEditRow(expense_id=report_id, actor_user_id=user.id, actor_name=user.name,
                edited_at=datetime.now(UTC), changes={}, receipt_action=action))
            session.flush()
            report = ExpenseReport.model_validate(row)
        self.retry_receipt_deletions()
        return self._reports_with_names([report])[0]

    def receipt(self, report_id: int, user: User) -> str:
        self.get_report(report_id, user)
        with Session(self._engine) as session:
            receipt = session.get(_ExpenseReceiptRow, report_id)
            if receipt is None:
                raise ExpenseReportNotFound("Receipt photo not found")
            if receipt.public_id:
                return receipt_storage.viewing_url(receipt.public_id, receipt.image_format or "jpg")
            # Compatibility until the migration command moves older binary photos.
            return "data:image/jpeg;base64," + base64.b64encode(receipt.image).decode("ascii")

    def remove_receipt(self, report_id: int, user: User) -> None:
        self.get_report(report_id, user)
        with Session(self._engine) as session, session.begin():
            lock_sqlite_writer(session)
            session.scalar(select(_ExpenseReportRow).where(_ExpenseReportRow.id == report_id).with_for_update())
            receipt = session.get(_ExpenseReceiptRow, report_id)
            if receipt:
                if receipt.public_id:
                    session.merge(_ReceiptDeletionRow(public_id=receipt.public_id, queued_at=datetime.now(UTC)))
                session.delete(receipt)
                session.add(_ExpenseEditRow(expense_id=report_id, actor_user_id=user.id, actor_name=user.name,
                    edited_at=datetime.now(UTC), changes={}, receipt_action="removed"))
        self.retry_receipt_deletions()

    def retry_receipt_deletions(self, limit: int = 3) -> int:
        with Session(self._engine) as session:
            pending = list(session.scalars(select(_ReceiptDeletionRow.public_id).limit(limit)))
        completed = 0
        for public_id in pending:
            try:
                if not receipt_storage.destroy(public_id):
                    continue
            except Exception:
                continue  # Keep durable work for the next request or cleanup run.
            with Session(self._engine) as session, session.begin():
                session.execute(delete(_ReceiptDeletionRow).where(_ReceiptDeletionRow.public_id == public_id))
            completed += 1
        return completed

    def migrate_receipt_photos(self) -> int:
        migrated = 0
        with Session(self._engine) as session:
            ids = list(session.scalars(select(_ExpenseReceiptRow.expense_id).where(_ExpenseReceiptRow.image.is_not(None))))
        for report_id in ids:
            with self._receipt_transaction() as session:
                lock_sqlite_writer(session)
                row = session.scalar(select(_ExpenseReceiptRow).where(_ExpenseReceiptRow.expense_id == report_id).with_for_update())
                if row is None or row.image is None:
                    continue
                photo = "data:image/jpeg;base64," + base64.b64encode(row.image).decode("ascii")
                asset = receipt_storage.upload(photo)
                session.info.setdefault("new_receipt_assets", []).append(asset["public_id"])
                row.asset_id, row.public_id, row.secure_url = asset["asset_id"], asset["public_id"], asset["secure_url"]
                row.image_format, row.size_bytes, row.image = asset["format"], asset["bytes"], None
            migrated += 1
        return migrated

    def reimbursed_totals_paise(
        self, restaurant_id: int | None, *, date_from: datetime | None = None, date_before: datetime | None = None,
    ) -> dict[str, int]:
        query = select(_ExpenseReportRow.spend_method, _ExpenseReportRow.amount_paise).where(
            _ExpenseReportRow.stored_status == "reimbursed", _ExpenseReportRow.rejected_at.is_(None),
        )
        query = self._filter_reports(query, restaurant_id, date_from, date_before)
        totals = {"cash": 0, "card": 0, "upi": 0}
        with Session(self._engine) as session:
            for method, amount in session.execute(query.execution_options(yield_per=256)):
                totals[method] += amount
        return totals
