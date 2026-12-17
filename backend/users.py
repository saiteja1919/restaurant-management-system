import hashlib
import hmac
import secrets
from collections.abc import Iterable
from enum import StrEnum
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, with_config
from sqlalchemy import CheckConstraint, Engine, ForeignKey, delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Mapped, Session, mapped_column
from typing_extensions import TypedDict

from database import Base, SQLITE_INTEGER_MAX, SQLITE_INTEGER_MIN
from restaurants import RestaurantMenuRepository


class Role(StrEnum):
    ADMIN = "admin"
    CAPTAIN = "captain"


_Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
_Username = Annotated[
    str,
    StringConstraints(strip_whitespace=True, to_lower=True, pattern=r"^[A-Za-z0-9._@-]{3,64}$"),
]
_Password = Annotated[str, Field(min_length=8, max_length=128)]
_RestaurantIds = list[Annotated[int, Field(strict=True)]]


class UserInput(BaseModel):
    name: _Name
    username: _Username
    password: _Password
    role: Role
    restaurant_ids: _RestaurantIds = []


@with_config(ConfigDict(extra="forbid"))
class UserUpdate(TypedDict, total=False):
    name: _Name
    password: _Password
    role: Role
    is_active: bool
    restaurant_ids: _RestaurantIds


class User(BaseModel):
    """A user as returned by the API. Admins can use every restaurant, so their list is empty."""

    id: int
    name: str
    username: str
    role: Role
    is_active: bool
    restaurant_ids: list[int]

    def can_access_restaurant(self, restaurant_id: int) -> bool:
        return self.role == Role.ADMIN or restaurant_id in self.restaurant_ids


class UserNotFound(LookupError):
    pass


class UsernameTaken(ValueError):
    pass


class UnknownRestaurants(ValueError):
    pass


class _UserRow(Base):
    __tablename__ = "users"
    __table_args__ = (CheckConstraint("role IN ('admin', 'captain')", name="ck_users_role"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str]
    username: Mapped[str] = mapped_column(unique=True)
    password_hash: Mapped[str]
    role: Mapped[str]
    is_active: Mapped[bool] = mapped_column(default=True)
    # Part of every token; raising it signs the user out everywhere.
    token_version: Mapped[int] = mapped_column(default=0)


class _UserRestaurantRow(Base):
    __tablename__ = "user_restaurants"

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), primary_key=True)
    restaurant_id: Mapped[int] = mapped_column(ForeignKey("restaurants.id"), primary_key=True)


_SCRYPT = {"n": 2**14, "r": 8, "p": 1}


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    return f"{salt.hex()}${hashlib.scrypt(password.encode(), salt=salt, **_SCRYPT).hex()}"


def verify_password(password: str, password_hash: str) -> bool:
    salt, _, expected = password_hash.partition("$")
    actual = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), **_SCRYPT)
    return hmac.compare_digest(actual, bytes.fromhex(expected))


# Checked when the username is unknown, so both cases take the same time.
_DUMMY_HASH = hash_password(secrets.token_hex())


class UserRepository:
    def __init__(self, engine: Engine, restaurants: RestaurantMenuRepository) -> None:
        self._engine = engine
        self._restaurants = restaurants

    @staticmethod
    def _to_users(session: Session, rows: list[_UserRow]) -> list[User]:
        allocations: dict[int, list[int]] = {row.id: [] for row in rows}
        query = (
            select(_UserRestaurantRow)
            .where(_UserRestaurantRow.user_id.in_(allocations))
            .order_by(_UserRestaurantRow.restaurant_id)
        )
        for allocation in session.scalars(query):
            allocations[allocation.user_id].append(allocation.restaurant_id)
        return [
            User(
                id=row.id,
                name=row.name,
                username=row.username,
                role=Role(row.role),
                is_active=row.is_active,
                restaurant_ids=allocations[row.id],
            )
            for row in rows
        ]

    def _check_restaurants(self, restaurant_ids: Iterable[int]) -> None:
        known = {restaurant.id for restaurant in self._restaurants.list_restaurants()}
        if unknown := sorted(set(restaurant_ids) - known):
            raise UnknownRestaurants(f"Unknown restaurant: {', '.join(map(str, unknown))}")

    @staticmethod
    def _replace_allocations(session: Session, user_id: int, restaurant_ids: Iterable[int]) -> None:
        session.execute(delete(_UserRestaurantRow).where(_UserRestaurantRow.user_id == user_id))
        session.add_all(
            _UserRestaurantRow(user_id=user_id, restaurant_id=restaurant_id)
            for restaurant_id in sorted(set(restaurant_ids))
        )
        session.flush()

    def create_user(self, user: UserInput) -> User:
        restaurant_ids = [] if user.role == Role.ADMIN else user.restaurant_ids
        self._check_restaurants(restaurant_ids)
        with Session(self._engine) as session, session.begin():
            row = _UserRow(
                name=user.name,
                username=user.username,
                password_hash=hash_password(user.password),
                role=user.role.value,
            )
            session.add(row)
            try:
                session.flush()
            except IntegrityError as error:
                raise UsernameTaken("This username is already taken") from error
            self._replace_allocations(session, row.id, restaurant_ids)
            return self._to_users(session, [row])[0]

    def update_user(self, user_id: int, changes: UserUpdate) -> User:
        if not SQLITE_INTEGER_MIN <= user_id <= SQLITE_INTEGER_MAX:
            raise UserNotFound("User not found")
        with Session(self._engine) as session, session.begin():
            row = session.get(_UserRow, user_id)
            if row is None:
                raise UserNotFound("User not found")
            if "restaurant_ids" in changes:
                # Existing assignments still allow staff to read an archived restaurant's order history.
                current = session.scalars(select(_UserRestaurantRow.restaurant_id).where(_UserRestaurantRow.user_id == user_id))
                self._check_restaurants(set(changes["restaurant_ids"]).difference(current))
            if "name" in changes:
                row.name = changes["name"]
            if "role" in changes:
                row.role = changes["role"].value
            if "is_active" in changes:
                row.is_active = changes["is_active"]
            if "password" in changes:
                row.password_hash = hash_password(changes["password"])
            if "password" in changes or changes.get("is_active") is False:
                row.token_version += 1
            if row.role == Role.ADMIN:
                self._replace_allocations(session, user_id, [])
            elif "restaurant_ids" in changes:
                self._replace_allocations(session, user_id, changes["restaurant_ids"])
            session.flush()
            return self._to_users(session, [row])[0]

    def list_users(self) -> list[User]:
        with Session(self._engine) as session:
            return self._to_users(
                session, list(session.scalars(select(_UserRow).order_by(_UserRow.id)))
            )

    def get_names(self, user_ids: Iterable[int]) -> dict[int, str]:
        query = select(_UserRow.id, _UserRow.name).where(_UserRow.id.in_(set(user_ids)))
        with Session(self._engine) as session:
            return {user_id: name for user_id, name in session.execute(query)}

    def authenticate(self, username: str, password: str) -> tuple[User, int] | None:
        """Return the user and their token version when the credentials are right."""
        query = select(_UserRow).where(_UserRow.username == username.strip().lower())
        with Session(self._engine) as session:
            row = session.scalars(query).one_or_none()
            matches = verify_password(password, row.password_hash if row else _DUMMY_HASH)
            if row is None or not matches or not row.is_active:
                return None
            return self._to_users(session, [row])[0], row.token_version

    def get_session_user(self, user_id: int, token_version: int) -> User | None:
        """Return the user a token was issued to, unless it has been revoked since."""
        with Session(self._engine) as session:
            row = session.get(_UserRow, user_id)
            if row is None or not row.is_active or row.token_version != token_version:
                return None
            return self._to_users(session, [row])[0]
