import json
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Annotated

from fastapi import APIRouter, Depends, FastAPI, HTTPException, Query, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.security import HTTPBearer
from pydantic import AwareDatetime, BaseModel

from auth import (
    TOKEN_LIFETIME,
    CurrentUser,
    create_token,
    load_secret,
    require_admin,
    require_restaurant_access,
    require_valid_token,
)
from billing import (
    AccountingPage,
    Bill,
    BillingConflict,
    BillingRepository,
    BillingResourceNotFound,
    BillItemReduction,
    InvalidOrder,
    OrderInput,
    PaymentInput,
    PaymentMethod,
)
from database import DATABASE_URL, SQLITE_INTEGER_MAX, Base, create_database_engine
from menus import (
    Menu,
    MenuInput,
    MenuItem,
    MenuItemBatch,
    MenuItemBatchRejected,
    MenuItemBatchResult,
    MenuItemInput,
    MenuItemUpdate,
    MenuRepository,
    MenuResourceNotFound,
    MenuWithItems,
)
from restaurants import Restaurant, RestaurantInput, RestaurantMenuRepository
from users import (
    Role,
    UnknownRestaurants,
    User,
    UserInput,
    UsernameTaken,
    UserNotFound,
    UserRepository,
    UserUpdate,
)


@asynccontextmanager
async def lifespan(
    _: FastAPI,
) -> AsyncIterator[dict[str, object]]:
    engine = create_database_engine(DATABASE_URL)
    try:
        Base.metadata.create_all(engine)
        restaurants = RestaurantMenuRepository(engine)
        menus = MenuRepository(engine, restaurants)
        users = UserRepository(engine, restaurants)
        yield {
            "jwt_secret": load_secret(),
            "restaurant_repository": restaurants,
            "menu_repository": menus,
            "user_repository": users,
            "billing_repository": BillingRepository(engine, restaurants, menus, users),
        }
    finally:
        engine.dispose()


# The bearer scheme only adds the "Authorize" button to /docs; the middleware does the checking.
app = FastAPI(lifespan=lifespan, dependencies=[Depends(HTTPBearer(auto_error=False))])
app.middleware("http")(require_valid_token)

# Routes are admin-only unless they are on `app` itself, where each one checks access.
admin = APIRouter(dependencies=[Depends(require_admin)])
RestaurantAccess = Depends(require_restaurant_access)


def get_user_repository(request: Request) -> UserRepository:
    return request.state.user_repository


Users = Annotated[UserRepository, Depends(get_user_repository)]


class Credentials(BaseModel):
    username: str
    password: str


class LoginResult(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    user: User


@app.post("/auth/login")
def log_in(credentials: Credentials, request: Request, users: Users) -> LoginResult:
    result = users.authenticate(credentials.username, credentials.password)
    if result is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Wrong username or password")
    user, token_version = result
    return LoginResult(
        access_token=create_token(user.id, token_version, request.state.jwt_secret),
        expires_in=int(TOKEN_LIFETIME.total_seconds()),
        user=user,
    )


@app.get("/auth/me")
def get_signed_in_user(user: CurrentUser) -> User:
    return user


@app.exception_handler(UserNotFound)
@app.exception_handler(BillingResourceNotFound)
async def resource_not_found(_: Request, error: Exception) -> JSONResponse:
    return JSONResponse(status_code=status.HTTP_404_NOT_FOUND, content={"detail": str(error)})


@app.exception_handler(UsernameTaken)
@app.exception_handler(BillingConflict)
async def conflict(_: Request, error: Exception) -> JSONResponse:
    return JSONResponse(status_code=status.HTTP_409_CONFLICT, content={"detail": str(error)})


@app.exception_handler(UnknownRestaurants)
@app.exception_handler(InvalidOrder)
async def invalid_request(_: Request, error: Exception) -> JSONResponse:
    return JSONResponse(
        status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, content={"detail": str(error)}
    )


@admin.get("/users")
def list_users(users: Users) -> list[User]:
    return users.list_users()


@admin.post("/users", status_code=status.HTTP_201_CREATED)
def create_user(user: UserInput, users: Users) -> User:
    return users.create_user(user)


@admin.patch("/users/{user_id}")
def update_user(user_id: int, changes: UserUpdate, users: Users, current: CurrentUser) -> User:
    """Change a user. Admins can't demote or deactivate themselves, so one always remains."""
    demoted = changes.get("role", Role.ADMIN) != Role.ADMIN
    if user_id == current.id and (demoted or changes.get("is_active") is False):
        raise HTTPException(
            status.HTTP_409_CONFLICT, "You can't remove your own admin access. Ask another admin."
        )
    return users.update_user(user_id, changes)


def get_repository(request: Request) -> RestaurantMenuRepository:
    return request.state.restaurant_repository


Repository = Annotated[RestaurantMenuRepository, Depends(get_repository)]


@admin.post("/restaurants", status_code=status.HTTP_201_CREATED)
def create_restaurant(restaurant: RestaurantInput, repository: Repository) -> Restaurant:
    return repository.create_restaurant(
        restaurant.name, restaurant.location, restaurant.table_count
    )


@app.get("/restaurants")
def list_restaurants(repository: Repository, user: CurrentUser) -> list[Restaurant]:
    """Admins see every restaurant, captains only the ones allocated to them."""
    return [r for r in repository.list_restaurants() if user.can_access_restaurant(r.id)]


@app.get("/restaurants/{restaurant_id}", dependencies=[RestaurantAccess])
def get_restaurant(restaurant_id: int, repository: Repository) -> Restaurant:
    restaurant = repository.get_restaurant(restaurant_id)
    if restaurant is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Restaurant not found")
    return restaurant


def get_billing_repository(request: Request) -> BillingRepository:
    return request.state.billing_repository


Billing = Annotated[BillingRepository, Depends(get_billing_repository)]


@admin.put("/restaurants/{restaurant_id}")
def update_restaurant(
    restaurant_id: int, restaurant: RestaurantInput, repository: Repository, billing: Billing
) -> Restaurant:
    if repository.get_restaurant(restaurant_id) is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Restaurant not found")
    busy = [bill.table_number for bill in billing.list_open_bills(restaurant_id)]
    if busy and max(busy) > restaurant.table_count:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            f"Table {max(busy)} has an open bill. Close it before removing the table.",
        )
    updated = repository.update_restaurant(
        restaurant_id, restaurant.name, restaurant.location, restaurant.table_count
    )
    if updated is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Restaurant not found")
    return updated


def get_menu_repository(request: Request) -> MenuRepository:
    return request.state.menu_repository


Menus = Annotated[MenuRepository, Depends(get_menu_repository)]


@app.exception_handler(MenuResourceNotFound)
async def menu_resource_not_found(_: Request, error: MenuResourceNotFound) -> JSONResponse:
    return JSONResponse(
        status_code=status.HTTP_404_NOT_FOUND, content={"detail": str(error)}
    )


@admin.post("/menus", status_code=status.HTTP_201_CREATED)
def create_menu(menu: MenuInput, repository: Menus) -> Menu:
    return repository.create_menu(menu.name, menu.brand)


@admin.get("/menus")
def list_menus(repository: Menus) -> list[Menu]:
    return repository.list_menus()


async def _decode_json_pairs(request: Request) -> object:
    try:
        # Keep JSON object pairs so repeated keys survive decoding.
        return json.loads(await request.body(), object_pairs_hook=tuple)
    except ValueError:
        return None


def _has_repeated_keys(prices: object) -> bool:
    return isinstance(prices, tuple) and len(prices) != len(dict(prices))


def _repeated_label_error(loc: tuple[str | int, ...]) -> dict[str, object]:
    return {"loc": loc, "msg": "Portion labels must be unique", "type": "value_error"}


async def reject_repeated_portion_labels(request: Request) -> None:
    payload = await _decode_json_pairs(request)
    if isinstance(payload, tuple) and _has_repeated_keys(dict(payload).get("prices")):
        raise RequestValidationError([_repeated_label_error(("body", "prices"))])


async def reject_repeated_portion_labels_in_batch(request: Request) -> None:
    payload = await _decode_json_pairs(request)
    if not isinstance(payload, tuple):
        return
    entries = dict(payload).get("items")
    if not isinstance(entries, list):
        return
    errors = [
        _repeated_label_error(("body", "items", index, "prices"))
        for index, entry in enumerate(entries)
        if isinstance(entry, tuple) and _has_repeated_keys(dict(entry).get("prices"))
    ]
    if errors:
        raise RequestValidationError(errors)


@app.exception_handler(MenuItemBatchRejected)
async def menu_item_batch_rejected(_: Request, error: MenuItemBatchRejected) -> JSONResponse:
    return JSONResponse(
        status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
        content={
            "detail": [
                {"loc": ["body", "items", index, "id"], "msg": message, "type": "value_error"}
                for index, message in error.errors
            ]
        },
    )


@admin.post(
    "/menus/{menu_id}/items",
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(reject_repeated_portion_labels)],
)
def add_menu_item(menu_id: int, item: MenuItemInput, repository: Menus) -> MenuItem:
    return repository.add_menu_item(menu_id, item)


@admin.post(
    "/menus/{menu_id}/items/batch",
    dependencies=[Depends(reject_repeated_portion_labels_in_batch)],
)
def save_menu_items(menu_id: int, batch: MenuItemBatch, repository: Menus) -> MenuItemBatchResult:
    """Add and update many items on a menu at once.

    New entries that repeat an item's name and category are skipped. If any entry is invalid,
    nothing is saved.
    """
    return repository.save_menu_items(menu_id, batch.items)


@app.get("/menus/{menu_id}")
def get_menu_with_items(menu_id: int, repository: Menus, user: CurrentUser) -> MenuWithItems:
    """Captains can open a menu only if one of their restaurants serves it."""
    if user.role != Role.ADMIN and not repository.is_served_at_any(menu_id, user.restaurant_ids):
        raise MenuResourceNotFound("Menu not found")
    return repository.get_menu_with_items(menu_id)


@admin.patch("/menu-items/{item_id}", dependencies=[Depends(reject_repeated_portion_labels)])
def update_menu_item(item_id: int, changes: MenuItemUpdate, repository: Menus) -> MenuItem:
    return repository.update_menu_item(item_id, changes)


@admin.post(
    "/restaurants/{restaurant_id}/menus/{menu_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def assign_menu_to_restaurant(restaurant_id: int, menu_id: int, repository: Menus) -> None:
    repository.assign_menu_to_restaurant(restaurant_id, menu_id)


@app.get("/restaurants/{restaurant_id}/menus", dependencies=[RestaurantAccess])
def list_menus_by_restaurant(restaurant_id: int, repository: Menus) -> list[Menu]:
    return repository.list_menus_by_restaurant(restaurant_id)


@app.get("/restaurants/{restaurant_id}/bills", dependencies=[RestaurantAccess])
def list_open_bills(restaurant_id: int, repository: Repository, billing: Billing) -> list[Bill]:
    """Open bills, one per occupied table."""
    if repository.get_restaurant(restaurant_id) is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Restaurant not found")
    return billing.list_open_bills(restaurant_id)


@app.post(
    "/restaurants/{restaurant_id}/tables/{table_number}/items", dependencies=[RestaurantAccess]
)
def add_items_to_table(
    restaurant_id: int, table_number: int, order: OrderInput, billing: Billing, user: CurrentUser
) -> Bill:
    """Add items to the table's bill. The first order opens the bill."""
    return billing.add_items(restaurant_id, table_number, order.items, user.id)


def get_accessible_bill(bill_id: int, billing: Billing, user: CurrentUser) -> Bill:
    bill = billing.get_bill(bill_id)
    if not user.can_access_restaurant(bill.restaurant_id):
        raise BillingResourceNotFound("Bill not found")
    return bill


AccessibleBill = Annotated[Bill, Depends(get_accessible_bill)]


@app.get("/bills/{bill_id}")
def get_bill(bill: AccessibleBill) -> Bill:
    return bill


@app.patch("/bills/{bill_id}/items/{bill_item_id}")
def reduce_bill_item(
    bill_item_id: int,
    change: BillItemReduction,
    bill: AccessibleBill,
    billing: Billing,
    user: CurrentUser,
) -> Bill:
    """Lower an item's quantity (0 removes it). A reason is required and kept in the history."""
    return billing.reduce_item(bill.id, bill_item_id, change, user.id)


@app.post("/bills/{bill_id}/payment")
def pay_bill(
    payment: PaymentInput, bill: AccessibleBill, billing: Billing, user: CurrentUser
) -> Bill:
    """Record a cash or UPI payment with the customer's details and close the bill."""
    return billing.pay_bill(bill.id, payment, user.id)


@admin.get("/accounting")
def list_accounting(
    billing: Billing,
    restaurant_id: Annotated[int | None, Query(ge=0, le=SQLITE_INTEGER_MAX)] = None,
    method: PaymentMethod | None = None,
    received_from: AwareDatetime | None = None,
    received_before: AwareDatetime | None = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0, le=SQLITE_INTEGER_MAX)] = 0,
) -> AccountingPage:
    """Payments received, newest first, with cash and UPI totals for the same filters."""
    return billing.list_accounting(
        restaurant_id, method, received_from, received_before, limit, offset
    )


app.include_router(admin)
