import json
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import UTC, date, datetime
from os import getenv
from typing import Annotated

from fastapi import APIRouter, Depends, FastAPI, HTTPException, Path, Query, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, Response
from fastapi.security import HTTPBearer
from pydantic import AwareDatetime, BaseModel

from attendance import (
    AttendanceConflict,
    AttendanceDay,
    AttendanceNotFound,
    AttendanceInvalid,
    AttendanceReport,
    AttendanceRepository,
    Punch,
    PunchCorrectionInput,
    PunchInput,
    RosterInput,
    RosterMember,
    RosterUpdate,
    ReportPeriod,
    migrate_attendance_work_hours,
)
from auth import (
    TOKEN_LIFETIME,
    CurrentUser,
    create_token,
    load_secret,
    require_admin,
    require_restaurant_access,
    require_valid_token,
)
from attendance_pdf import attendance_pdf_filename, build_attendance_pdf
from database import SQLITE_INTEGER_MAX, Base, create_database_engine, get_database_url
from expenses import (
    ExpenseReceiptInput,
    ExpenseReport,
    ExpenseReportInput,
    ExpenseReportNotFound,
    ExpenseReportPage,
    ExpenseRepository,
    ExpenseStatus,
    ExpenseStatusConflict,
    ExpenseStatusUpdate,
    migrate_expense_reports,
)
from images import ImageUploadSignature, image_upload_signature
from menus import (
    Menu,
    MenuInput,
    MenuNameInput,
    MenuItem,
    MenuItemBatch,
    MenuItemBatchRejected,
    MenuItemBatchResult,
    MenuItemInput,
    MenuItemUpdate,
    MenuRepository,
    MenuResourceNotFound,
    MenuWithItems,
    InvalidRestaurantItem,
    RestaurantItemInput,
    RestaurantItemStatus,
    RestaurantItemStatusInput,
    RestaurantMenuItem,
    RestaurantsItemInput,
    RestaurantsItemStatusInput,
    NewMenuItem,
    migrate_archived_menus,
    migrate_menu_items,
)
from money import RupeeAmount, format_rupees, rupees_to_paise
from orders import (
    BillChargesUpdate,
    AccountingPage,
    BillAmounts,
    BillPromoUpdate,
    InvalidCheckout,
    InvalidOrderItem,
    InvalidPromoCode,
    InvalidTableNumber,
    Order,
    OrderAbandonment,
    OrderBill,
    OrderBilling,
    OrderCheckoutInput,
    OrderConflict,
    OrderCustomerUpdate,
    OrderInput,
    OrderItem,
    OrderItemAddition,
    OrderItemBatchAddition,
    OrderItemQuantityUpdate,
    OrderItemRemoval,
    OrderPage,
    OrderPayment,
    OrderPaymentInput,
    PaymentMethod,
    SplitPaymentInput,
    OrderRepository,
    OrderResourceNotFound,
    OrderStatusFilter,
    OrderTableTransfer,
    OrderType,
    PromoCodeInput,
    PromoCodeSuggestion,
    TableOrderSummary,
    UpiReferenceDecision,
    UpiReferenceRequest,
    UpiReferenceSubmission,
    UpiReferenceUpdate,
    migrate_checkout_attribution,
    migrate_bill_charges,
    migrate_abandonment_attribution,
    migrate_order_invoice_numbers,
    migrate_promo_codes,
)
from restaurants import (
    Restaurant,
    RestaurantInput,
    RestaurantMenuRepository,
    RestaurantUpdate,
    TableChangeConflict,
    TableLayout,
    TableNameInput,
    TableNotFound,
    migrate_archived_restaurants,
)
from sales_analytics import InvalidSalesRange, SalesAnalyticsRepository, SalesGrouping, SalesReport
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
    engine = create_database_engine(get_database_url())
    try:
        migrate_order_invoice_numbers(engine)
        Base.metadata.create_all(engine)
        migrate_attendance_work_hours(engine)
        migrate_bill_charges(engine)
        migrate_expense_reports(engine)
        migrate_archived_restaurants(engine)
        migrate_checkout_attribution(engine)
        migrate_abandonment_attribution(engine)
        migrate_archived_menus(engine)
        migrate_menu_items(engine)
        migrate_promo_codes(engine)
        restaurants = RestaurantMenuRepository(engine)
        menus = MenuRepository(engine, restaurants)
        users = UserRepository(engine, restaurants)
        yield {
            "jwt_secret": load_secret(),
            "restaurant_repository": restaurants,
            "menu_repository": menus,
            "order_repository": OrderRepository(engine, menus, users),
            "user_repository": users,
            "expense_repository": ExpenseRepository(engine, users),
            "attendance_repository": AttendanceRepository(engine, restaurants),
            "sales_analytics": SalesAnalyticsRepository(engine),
        }
    finally:
        engine.dispose()


app = FastAPI(lifespan=lifespan, dependencies=[Depends(HTTPBearer(auto_error=False))])
app.middleware("http")(require_valid_token)
if frontend_origin := getenv("FRONTEND_ORIGIN", "").strip().rstrip("/"):
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[frontend_origin],
        allow_methods=["DELETE", "GET", "PATCH", "POST", "PUT"],
        allow_headers=["Authorization", "Content-Type"],
    )

admin = APIRouter(dependencies=[Depends(require_admin)])
RestaurantAccess = Depends(require_restaurant_access)


def get_attendance_repository(request: Request) -> AttendanceRepository:
    return request.state.attendance_repository


Attendance = Annotated[AttendanceRepository, Depends(get_attendance_repository)]
AttendanceId = Annotated[int, Path(ge=1, le=SQLITE_INTEGER_MAX)]


@app.exception_handler(AttendanceNotFound)
async def attendance_not_found(_: Request, error: Exception) -> JSONResponse:
    return JSONResponse(status_code=status.HTTP_404_NOT_FOUND, content={"detail": str(error)})


@app.exception_handler(AttendanceConflict)
async def attendance_conflict(_: Request, error: Exception) -> JSONResponse:
    return JSONResponse(status_code=status.HTTP_409_CONFLICT, content={"detail": str(error)})


@app.exception_handler(AttendanceInvalid)
async def attendance_invalid(_: Request, error: Exception) -> JSONResponse:
    return JSONResponse(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, content={"detail": str(error)})


@admin.get("/attendance/roster")
def list_attendance_roster(repository: Attendance) -> list[RosterMember]:
    return repository.list_roster()


@admin.post("/attendance/roster", status_code=status.HTTP_201_CREATED)
def add_attendance_member(entry: RosterInput, repository: Attendance) -> RosterMember:
    return repository.add_member(entry)


@admin.patch("/attendance/roster/{member_id}")
def update_attendance_member(member_id: AttendanceId, changes: RosterUpdate, repository: Attendance) -> RosterMember:
    return repository.update_member(member_id, changes)


@app.get("/restaurants/{restaurant_id}/attendance", dependencies=[RestaurantAccess])
def get_attendance_day(restaurant_id: AttendanceId, repository: Attendance, day: date | None = None) -> AttendanceDay:
    return repository.get_day(restaurant_id, day)


@app.get("/attendance")
def get_all_attendance_day(repository: Attendance, user: CurrentUser, day: date | None = None) -> AttendanceDay:
    return repository.get_day(None, day, restaurant_ids=None if user.role == Role.ADMIN else user.restaurant_ids)


@app.get("/restaurants/{restaurant_id}/attendance/report", dependencies=[RestaurantAccess])
def get_attendance_report(
    restaurant_id: AttendanceId, repository: Attendance, period: ReportPeriod = ReportPeriod.DAY,
    day: date | None = None, member_id: Annotated[int | None, Query(ge=1, le=SQLITE_INTEGER_MAX)] = None,
) -> AttendanceReport:
    return repository.get_report(restaurant_id, period, day, member_id)


@app.get("/attendance/report")
def get_all_attendance_report(
    repository: Attendance, user: CurrentUser, period: ReportPeriod = ReportPeriod.DAY,
    day: date | None = None, member_id: Annotated[int | None, Query(ge=1, le=SQLITE_INTEGER_MAX)] = None,
) -> AttendanceReport:
    return repository.get_report(
        None, period, day, member_id, restaurant_ids=None if user.role == Role.ADMIN else user.restaurant_ids,
    )


@app.post(
    "/restaurants/{restaurant_id}/attendance/{member_id}/punches",
    status_code=status.HTTP_201_CREATED, dependencies=[RestaurantAccess],
)
def add_attendance_punch(
    restaurant_id: AttendanceId, member_id: AttendanceId, entry: PunchInput, repository: Attendance, user: CurrentUser,
) -> Punch:
    return repository.add_punch(restaurant_id, member_id, entry, user)


@admin.patch("/restaurants/{restaurant_id}/attendance/{member_id}/punches/{punch_id}")
def correct_attendance_punch(
    restaurant_id: AttendanceId, member_id: AttendanceId, punch_id: AttendanceId,
    entry: PunchCorrectionInput, repository: Attendance, user: CurrentUser,
) -> Punch:
    return repository.correct_punch(restaurant_id, member_id, punch_id, entry, user)


@admin.post("/images/upload-signature")
def sign_image_upload() -> ImageUploadSignature:
    return image_upload_signature()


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
async def user_not_found(_: Request, error: Exception) -> JSONResponse:
    return JSONResponse(status_code=status.HTTP_404_NOT_FOUND, content={"detail": str(error)})


@app.exception_handler(UsernameTaken)
async def username_taken(_: Request, error: Exception) -> JSONResponse:
    return JSONResponse(status_code=status.HTTP_409_CONFLICT, content={"detail": str(error)})


@app.exception_handler(UnknownRestaurants)
async def unknown_restaurants(_: Request, error: Exception) -> JSONResponse:
    return JSONResponse(
        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, content={"detail": str(error)}
    )


@admin.get("/users")
def list_users(users: Users) -> list[User]:
    return users.list_users()


@admin.post("/users", status_code=status.HTTP_201_CREATED)
def create_user(user: UserInput, users: Users) -> User:
    return users.create_user(user)


@admin.patch("/users/{user_id}")
def update_user(user_id: int, changes: UserUpdate, users: Users, current: CurrentUser) -> User:
    """Admins can't demote or deactivate themselves, so one always remains."""
    demoted = changes.get("role", Role.ADMIN) != Role.ADMIN
    if user_id == current.id and (demoted or changes.get("is_active") is False):
        raise HTTPException(
            status.HTTP_409_CONFLICT, "You can't remove your own admin access. Ask another admin."
        )
    return users.update_user(user_id, changes)


def get_repository(request: Request) -> RestaurantMenuRepository:
    return request.state.restaurant_repository


Repository = Annotated[RestaurantMenuRepository, Depends(get_repository)]


@app.get("/attendance/report.pdf")
def download_all_attendance_report_pdf(
    report: Annotated[AttendanceReport, Depends(get_all_attendance_report)],
    member_id: Annotated[int | None, Query(ge=1, le=SQLITE_INTEGER_MAX)] = None,
) -> Response:
    return Response(
        content=build_attendance_pdf(report, None, member_id=member_id), media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{attendance_pdf_filename(report, member_id)}"', "Cache-Control": "no-store"},
    )


@app.get("/restaurants/{restaurant_id}/attendance/report.pdf", dependencies=[RestaurantAccess])
def download_attendance_report_pdf(
    restaurant_id: AttendanceId,
    report: Annotated[AttendanceReport, Depends(get_attendance_report)],
    restaurants: Repository,
    member_id: Annotated[int | None, Query(ge=1, le=SQLITE_INTEGER_MAX)] = None,
) -> Response:
    restaurant = restaurants.get_restaurant(restaurant_id, include_archived=True)
    if restaurant is None:
        raise AttendanceNotFound("Restaurant not found")
    return Response(
        content=build_attendance_pdf(report, restaurant, member_id=member_id), media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{attendance_pdf_filename(report, member_id)}"', "Cache-Control": "no-store"},
    )


@admin.post("/restaurants", status_code=status.HTTP_201_CREATED)
def create_restaurant(restaurant: RestaurantInput, repository: Repository) -> Restaurant:
    return repository.create_restaurant(
        restaurant.name, restaurant.location, restaurant.table_count
    )


@app.get("/restaurants")
def list_restaurants(repository: Repository, user: CurrentUser, include_archived: bool = False) -> list[Restaurant]:
    return [r for r in repository.list_restaurants(include_archived=include_archived) if user.can_access_restaurant(r.id)]


@app.get("/restaurants/{restaurant_id}", dependencies=[RestaurantAccess])
def get_restaurant(restaurant_id: int, repository: Repository, include_archived: bool = False) -> Restaurant:
    restaurant = repository.get_restaurant(restaurant_id, include_archived=include_archived)
    if restaurant is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Restaurant not found")
    return restaurant


@admin.put("/restaurants/{restaurant_id}")
def update_restaurant(
    restaurant_id: int, restaurant: RestaurantUpdate, repository: Repository
) -> Restaurant:
    updated = repository.update_restaurant(
        restaurant_id, restaurant.name, restaurant.location, restaurant.table_count, restaurant.remove_tables
    )
    if updated is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Restaurant not found")
    return updated


@admin.delete("/restaurants/{restaurant_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_restaurant(restaurant_id: int, repository: Repository) -> None:
    if not repository.archive_restaurant(restaurant_id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Restaurant not found")


@app.exception_handler(TableNotFound)
async def table_not_found(_: Request, error: TableNotFound) -> JSONResponse:
    return JSONResponse(status_code=status.HTTP_404_NOT_FOUND, content={"detail": str(error)})


@app.get("/restaurants/{restaurant_id}/tables", dependencies=[RestaurantAccess])
def get_table_layout(restaurant_id: int, repository: Repository, include_archived: bool = False) -> TableLayout:
    return repository.get_table_layout(restaurant_id, include_archived=include_archived)


@admin.patch("/restaurants/{restaurant_id}/tables/{table_number}", status_code=status.HTTP_204_NO_CONTENT)
def rename_table(restaurant_id: int, table_number: int, changes: TableNameInput, repository: Repository) -> None:
    repository.rename_table(restaurant_id, table_number, changes.name)


@admin.delete("/restaurants/{restaurant_id}/tables/{table_number}", status_code=status.HTTP_204_NO_CONTENT)
def delete_table(restaurant_id: int, table_number: int, repository: Repository) -> None:
    repository.delete_table(restaurant_id, table_number)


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


@admin.patch("/menus/{menu_id}")
def rename_menu(menu_id: int, menu: MenuNameInput, repository: Menus) -> Menu:
    return repository.rename_menu(menu_id, menu.name)


@admin.delete("/menus/{menu_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_menu(menu_id: int, repository: Menus) -> None:
    repository.delete_menu(menu_id)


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
        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        content={
            "detail": [
                {"loc": ["body", "items", index, error.field], "msg": message, "type": "value_error"}
                for index, message in error.errors
            ]
        },
    )


@admin.post(
    "/menus/{menu_id}/items",
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(reject_repeated_portion_labels)],
)
def add_menu_item(menu_id: int, item: NewMenuItem, repository: Menus) -> MenuItem:
    """Add an item to the menu. Pass `only_at` to sell it only at some of the restaurants serving the menu."""
    return repository.add_menu_item(menu_id, item, item.only_at)


@admin.post(
    "/menus/{menu_id}/items/batch",
    dependencies=[Depends(reject_repeated_portion_labels_in_batch)],
)
def save_menu_items(menu_id: int, batch: MenuItemBatch, repository: Menus) -> MenuItemBatchResult:
    """Add and update many items, skipping new entries with duplicate names and categories.

    Pass `restaurant_ids` to apply the rows only at those restaurants, and `update_default: false` to leave
    the menu itself unchanged.
    """
    return repository.save_menu_items(
        menu_id, batch.items, batch.restaurant_ids, update_default=batch.update_default
    )


@app.get("/menus/{menu_id}")
def get_menu_with_items(
    menu_id: int, repository: Menus, user: CurrentUser, include_discontinued: bool = False
) -> MenuWithItems:
    if user.role != Role.ADMIN and not repository.is_served_at_any(menu_id, user.restaurant_ids):
        raise MenuResourceNotFound("Menu not found")
    return repository.get_menu_with_items(menu_id, include_discontinued=include_discontinued and user.role == Role.ADMIN)


@admin.patch("/menu-items/{item_id}", dependencies=[Depends(reject_repeated_portion_labels)])
def update_menu_item(item_id: int, changes: MenuItemUpdate, repository: Menus) -> MenuItem:
    return repository.update_menu_item(item_id, changes)


@admin.post(
    "/restaurants/{restaurant_id}/menus/{menu_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def assign_menu_to_restaurant(restaurant_id: int, menu_id: int, repository: Menus) -> None:
    repository.assign_menu_to_restaurant(restaurant_id, menu_id)


@admin.delete(
    "/restaurants/{restaurant_id}/menus/{menu_id}", status_code=status.HTTP_204_NO_CONTENT
)
def unassign_menu_from_restaurant(restaurant_id: int, menu_id: int, repository: Menus) -> None:
    repository.unassign_menu_from_restaurant(restaurant_id, menu_id)


@app.get("/restaurants/{restaurant_id}/menus", dependencies=[RestaurantAccess])
def list_menus_by_restaurant(restaurant_id: int, repository: Menus) -> list[Menu]:
    return repository.list_menus_by_restaurant(restaurant_id)


@app.exception_handler(InvalidRestaurantItem)
async def invalid_restaurant_item(_: Request, error: InvalidRestaurantItem) -> JSONResponse:
    return JSONResponse(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, content={"detail": str(error)})


@app.get("/restaurants/{restaurant_id}/menu-items", dependencies=[RestaurantAccess])
def list_restaurant_menu_items(
    restaurant_id: int, repository: Menus, user: CurrentUser, include_discontinued: bool = False
) -> list[RestaurantMenuItem]:
    """Every item sold here, from all assigned menus, as this restaurant sells it, with its menu's name.

    Out-of-stock items are included with `status` `out_of_stock`. Admins can pass `include_discontinued=true`
    to also get items discontinued at this restaurant.
    """
    return repository.list_restaurant_menu_items(
        restaurant_id, include_discontinued=include_discontinued and user.role == Role.ADMIN
    )


@admin.put("/restaurants/{restaurant_id}/menu-items/{item_id}")
def set_restaurant_item(
    restaurant_id: int, item_id: int, values: RestaurantItemInput, repository: Menus
) -> RestaurantMenuItem:
    """Change an item at this restaurant only. Send the menu's values back to make it follow the menu again."""
    return repository.set_restaurant_item(restaurant_id, item_id, values)


@admin.put("/menu-items/{item_id}/restaurants")
def set_item_at_restaurants(item_id: int, body: RestaurantsItemInput, repository: Menus) -> list[RestaurantMenuItem]:
    """Give each listed restaurant the same version of the item, all or nothing."""
    return repository.set_restaurant_items(body.restaurant_ids, item_id, body)


@admin.put("/menu-items/{item_id}/restaurants/status")
def set_item_status_at_restaurants(
    item_id: int, body: RestaurantsItemStatusInput, repository: Menus
) -> list[RestaurantMenuItem]:
    """Set the item's state at each listed restaurant, all or nothing. Pass `in_default` to put it on or off the default menu."""
    return repository.set_item_statuses(
        body.restaurant_ids, item_id, body.status, can_see_discontinued=True, in_default=body.in_default
    )


@app.put("/restaurants/{restaurant_id}/menu-items/{item_id}/status", dependencies=[RestaurantAccess])
def set_restaurant_item_status(
    restaurant_id: int, item_id: int, body: RestaurantItemStatusInput, repository: Menus, user: CurrentUser
) -> RestaurantMenuItem:
    """Mark an item available, out of stock or (admins only) discontinued at this restaurant."""
    is_admin = user.role == Role.ADMIN
    if body.status == RestaurantItemStatus.DISCONTINUED and not is_admin:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Only admins can discontinue an item")
    return repository.set_item_status(restaurant_id, item_id, body.status, can_see_discontinued=is_admin)


def get_order_repository(request: Request) -> OrderRepository:
    return request.state.order_repository


Orders = Annotated[OrderRepository, Depends(get_order_repository)]


@admin.post("/promo-codes", status_code=status.HTTP_201_CREATED, response_model_exclude_none=True)
def create_promo_code(promo: PromoCodeInput, repository: Orders) -> PromoCodeInput:
    return repository.create_promo_code(promo)


def require_order_access(order_id: int, repository: Orders, user: CurrentUser) -> None:
    try:
        order = repository.get_order(order_id)
    except OrderResourceNotFound:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Order not found") from None
    if not user.can_access_restaurant(order.restaurant_id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Order not found")


@app.exception_handler(OrderResourceNotFound)
async def order_resource_not_found(_: Request, error: OrderResourceNotFound) -> JSONResponse:
    return JSONResponse(status_code=status.HTTP_404_NOT_FOUND, content={"detail": str(error)})


@app.exception_handler(InvalidOrderItem)
@app.exception_handler(InvalidPromoCode)
@app.exception_handler(InvalidCheckout)
@app.exception_handler(InvalidTableNumber)
async def invalid_order_input(
    _: Request, error: InvalidCheckout | InvalidOrderItem | InvalidPromoCode | InvalidTableNumber
) -> JSONResponse:
    return JSONResponse(
        status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, content={"detail": str(error)}
    )


@app.exception_handler(OrderConflict)
@app.exception_handler(TableChangeConflict)
async def order_conflict(_: Request, error: OrderConflict | TableChangeConflict) -> JSONResponse:
    return JSONResponse(status_code=status.HTTP_409_CONFLICT, content={"detail": str(error)})


@app.post(
    "/restaurants/{restaurant_id}/orders",
    status_code=status.HTTP_201_CREATED,
    dependencies=[RestaurantAccess],
)
def place_takeaway_order(restaurant_id: int, order: OrderInput, repository: Orders) -> Order:
    return repository.place_order(restaurant_id, order)


@app.get("/restaurants/{restaurant_id}/orders", dependencies=[RestaurantAccess], response_model_exclude_unset=True)
def list_restaurant_orders(
    restaurant_id: int,
    restaurants: Repository,
    repository: Orders,
    user: CurrentUser,
    order_type: OrderType | None = None,
    order_status: OrderStatusFilter | None = None,
    page: Annotated[int, Query(ge=1, le=SQLITE_INTEGER_MAX // 100)] = 1,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
) -> OrderPage:
    if restaurants.get_restaurant(restaurant_id, include_archived=True) is None:
        raise OrderResourceNotFound("Restaurant not found")
    return repository.list_orders(
        [restaurant_id], order_type, order_status, page, limit, include_biller=user.role == Role.ADMIN
    )


@app.get("/orders", response_model_exclude_unset=True)
def list_accessible_orders(
    user: CurrentUser,
    repository: Orders,
    order_type: OrderType | None = None,
    order_status: OrderStatusFilter | None = None,
    page: Annotated[int, Query(ge=1, le=SQLITE_INTEGER_MAX // 100)] = 1,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
) -> OrderPage:
    restaurant_ids = None if user.role == Role.ADMIN else user.restaurant_ids
    return repository.list_orders(
        restaurant_ids, order_type, order_status, page, limit, include_biller=user.role == Role.ADMIN
    )


@app.get("/restaurants/{restaurant_id}/orders/{invoice_number}", dependencies=[RestaurantAccess])
def view_order_by_invoice(restaurant_id: int, invoice_number: int, repository: Orders) -> Order:
    return repository.get_order_by_invoice(restaurant_id, invoice_number)


@app.post(
    "/restaurants/{restaurant_id}/tables/{table_number}/orders",
    status_code=status.HTTP_201_CREATED,
    dependencies=[RestaurantAccess],
)
def place_dine_in_order(restaurant_id: int, table_number: int, order: OrderInput, repository: Orders) -> Order:
    return repository.place_order(restaurant_id, order, table_number=table_number)


@app.get("/restaurants/{restaurant_id}/tables/{table_number}/orders/current", dependencies=[RestaurantAccess])
def get_current_table_order(restaurant_id: int, table_number: int, repository: Orders) -> Order:
    return repository.get_current_table_order(restaurant_id, table_number)


@app.get("/restaurants/{restaurant_id}/tables/orders/current", dependencies=[RestaurantAccess])
def list_current_table_orders(
    restaurant_id: int, restaurants: Repository, repository: Orders
) -> list[TableOrderSummary]:
    if restaurants.get_restaurant(restaurant_id) is None:
        raise OrderResourceNotFound("Restaurant not found")
    return repository.list_current_table_orders(restaurant_id)


@app.get("/orders/{order_id}", dependencies=[Depends(require_order_access)])
def get_order(order_id: int, repository: Orders) -> Order:
    return repository.get_order(order_id)


@app.get("/orders/{order_id}/billing", dependencies=[Depends(require_order_access)], response_model_exclude_unset=True)
def get_order_billing(order_id: int, repository: Orders, user: CurrentUser) -> OrderBilling:
    return repository.get_order_billing(order_id, include_biller=user.role == Role.ADMIN)


@app.get("/orders/{order_id}/menu-item-names", dependencies=[Depends(require_order_access)])
def get_order_item_names(order_id: int, repository: Menus) -> dict[int, str]:
    return repository.get_order_item_names(order_id)


@app.patch(
    "/orders/{order_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(require_order_access)],
)
def update_order_customer(order_id: int, changes: OrderCustomerUpdate, repository: Orders) -> None:
    repository.update_customer(order_id, changes)


@app.patch(
    "/orders/{order_id}/table",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(require_order_access)],
)
def transfer_order(order_id: int, transfer: OrderTableTransfer, repository: Orders) -> None:
    repository.transfer_table(order_id, transfer.table_number)


@app.post(
    "/orders/{order_id}/items",
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_order_access)],
)
def add_order_item(order_id: int, item: OrderItemAddition, repository: Orders) -> OrderItem:
    return repository.add_item(order_id, item)


@app.post(
    "/orders/{order_id}/items/batch",
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_order_access)],
)
def add_order_items(order_id: int, batch: OrderItemBatchAddition, repository: Orders) -> list[OrderItem]:
    return repository.add_items(order_id, batch.items)


@app.patch("/orders/{order_id}/items/{line_id}", dependencies=[Depends(require_order_access)])
def update_order_item_quantity(
    order_id: int, line_id: int, changes: OrderItemQuantityUpdate, repository: Orders
) -> OrderItem:
    return repository.update_quantity(order_id, line_id, changes.quantity)


@app.post(
    "/orders/{order_id}/items/{line_id}/remove",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(require_order_access)],
)
def remove_order_item(
    order_id: int, line_id: int, repository: Orders, removal: OrderItemRemoval | None = None
) -> None:
    repository.remove_item(order_id, line_id, removal.comment if removal else None)


@app.post(
    "/orders/{order_id}/abandon",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(require_order_access)],
)
def abandon_order(order_id: int, abandonment: OrderAbandonment, repository: Orders, user: CurrentUser) -> None:
    repository.abandon_order(order_id, abandonment.reason, user_id=user.id)


@app.post("/orders/{order_id}/checkout", dependencies=[Depends(require_order_access)])
def checkout_order(order_id: int, checkout: OrderCheckoutInput, repository: Orders, user: CurrentUser) -> OrderBill:
    return repository.checkout_order(order_id, checkout.order_total, checkout.amount_due, user_id=user.id)


@app.get("/orders/{order_id}/promo-codes", dependencies=[Depends(require_order_access)], response_model_exclude_none=True)
def list_order_promo_suggestions(order_id: int, repository: Orders) -> list[PromoCodeSuggestion]:
    return repository.list_order_promo_suggestions(order_id)


@app.put("/orders/{order_id}/promo-code", dependencies=[Depends(require_order_access)])
def set_bill_promo(order_id: int, promo: BillPromoUpdate, repository: Orders) -> BillAmounts:
    return repository.set_bill_promo(order_id, promo.code)


@app.put("/orders/{order_id}/charges", dependencies=[Depends(require_order_access)])
def set_bill_charges(order_id: int, charges: BillChargesUpdate, repository: Orders) -> BillAmounts:
    return repository.set_bill_charges(order_id, charges)


@app.post("/orders/{order_id}/payment", dependencies=[Depends(require_order_access)], response_model_exclude_none=True)
def record_payment(order_id: int, payment: OrderPaymentInput, repository: Orders) -> OrderPayment:
    return repository.record_payment(order_id, payment)


@app.post("/orders/{order_id}/payments", dependencies=[Depends(require_order_access)], response_model_exclude_none=True)
def record_split_payment(order_id: int, payment: SplitPaymentInput, repository: Orders) -> list[OrderPaymentInput]:
    return repository.record_split_payment(order_id, payment)


def _accounting_date_range(
    date_from: datetime | None, date_before: datetime | None,
) -> tuple[datetime | None, datetime | None]:
    try:
        start = date_from.astimezone(UTC) if date_from is not None else None
        end = date_before.astimezone(UTC) if date_before is not None else None
    except OverflowError as error:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Date is outside the supported range") from error
    if start is not None and end is not None and start >= end:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Start date must be before the end of the range")
    return start, end


AccountingLocation = Annotated[int | None, Query(ge=1, le=SQLITE_INTEGER_MAX)]


class AccountingScope:
    def __init__(
        self,
        restaurant_id: AccountingLocation = None,
        date_from: AwareDatetime | None = None,
        date_before: AwareDatetime | None = None,
    ) -> None:
        self.restaurant_id = restaurant_id
        self.start, self.before = _accounting_date_range(date_from, date_before)


ReportScope = Annotated[AccountingScope, Depends()]


@admin.get("/sales-analytics")
def sales_analytics(
    request: Request,
    restaurants: Repository,
    start_date: date,
    end_date: date,
    group_by: SalesGrouping = "day",
    restaurant_id: AccountingLocation = None,
) -> SalesReport:
    if restaurant_id is not None and restaurants.get_restaurant(restaurant_id, include_archived=True) is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Restaurant not found")
    try:
        return request.state.sales_analytics.report(restaurant_id, start_date, end_date, group_by)
    except InvalidSalesRange as error:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(error)) from error


@admin.get("/accounting")
def list_accounting(
    repository: Orders,
    restaurant_id: AccountingLocation = None,
    method: PaymentMethod | None = None,
    checked_out_from: AwareDatetime | None = None,
    checked_out_before: AwareDatetime | None = None,
    page: Annotated[int, Query(ge=1, le=SQLITE_INTEGER_MAX // 100)] = 1,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
) -> AccountingPage:
    start, end = _accounting_date_range(checked_out_from, checked_out_before)
    return repository.list_accounting(restaurant_id, method, page, limit, checked_out_from=start, checked_out_before=end)


def get_expense_repository(request: Request) -> ExpenseRepository:
    return request.state.expense_repository


Expenses = Annotated[ExpenseRepository, Depends(get_expense_repository)]
ExpenseReportID = Annotated[int, Path(ge=1, le=SQLITE_INTEGER_MAX)]


@app.exception_handler(ExpenseReportNotFound)
async def expense_report_not_found(_: Request, error: Exception) -> JSONResponse:
    return JSONResponse(status_code=status.HTTP_404_NOT_FOUND, content={"detail": str(error)})


@app.exception_handler(ExpenseStatusConflict)
async def expense_status_conflict(_: Request, error: Exception) -> JSONResponse:
    return JSONResponse(status_code=status.HTTP_409_CONFLICT, content={"detail": str(error)})


@app.post("/expense-reports", status_code=status.HTTP_201_CREATED)
def submit_expense_report(
    expense: ExpenseReportInput, repository: Expenses, restaurants: Repository, user: CurrentUser,
) -> ExpenseReport:
    require_restaurant_access(expense.restaurant_id, user)
    get_restaurant(expense.restaurant_id, restaurants)
    return repository.create(expense, user)


@app.put("/expense-reports/{report_id}")
def resubmit_expense_report(
    report_id: ExpenseReportID, expense: ExpenseReportInput,
    repository: Expenses, restaurants: Repository, user: CurrentUser,
) -> ExpenseReport:
    require_restaurant_access(expense.restaurant_id, user)
    get_restaurant(expense.restaurant_id, restaurants)
    return repository.resubmit(report_id, expense, user)


@app.get("/expense-reports")
def list_expense_reports(
    repository: Expenses,
    user: CurrentUser,
    scope: ReportScope,
    expense_status: Annotated[ExpenseStatus | None, Query(alias="status")] = None,
    search: Annotated[str | None, Query(max_length=200)] = None,
    amount_from: RupeeAmount | None = None,
    amount_to: RupeeAmount | None = None,
    submitted_by_user_id: Annotated[int | None, Query(gt=0, le=SQLITE_INTEGER_MAX)] = None,
    page: Annotated[int, Query(ge=1, le=SQLITE_INTEGER_MAX // 100)] = 1,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
) -> ExpenseReportPage:
    max_amount = format_rupees(SQLITE_INTEGER_MAX)
    for amount in (amount_from, amount_to):
        if amount is not None and (
            len(amount) > len(max_amount) or (len(amount) == len(max_amount) and amount > max_amount)
        ):
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Expense amount filter is outside the supported range")
    min_paise = rupees_to_paise(amount_from) if amount_from is not None else None
    max_paise = rupees_to_paise(amount_to) if amount_to is not None else None
    if min_paise is not None and max_paise is not None and min_paise > max_paise:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Minimum expense amount must be at or below the maximum")
    return repository.list_reports(
        user, scope.restaurant_id, page, limit, status=expense_status, date_from=scope.start, date_before=scope.before,
        search=search, min_paise=min_paise, max_paise=max_paise, submitted_by_user_id=submitted_by_user_id,
    )


@app.get("/expense-reports/{report_id}/receipt")
def get_expense_receipt(report_id: ExpenseReportID, repository: Expenses, user: CurrentUser) -> JSONResponse:
    return JSONResponse({"url": repository.receipt(report_id, user), "expires_in": 300}, headers={"Cache-Control": "no-store"})


@app.put("/expense-reports/{report_id}/receipt")
def upload_expense_receipt(
    report_id: ExpenseReportID, receipt: ExpenseReceiptInput, repository: Expenses, user: CurrentUser,
) -> ExpenseReport:
    return repository.upload_receipt(report_id, receipt.receipt_photo, user)


@app.delete("/expense-reports/{report_id}/receipt", status_code=status.HTTP_204_NO_CONTENT)
def remove_expense_receipt(report_id: ExpenseReportID, repository: Expenses, user: CurrentUser) -> None:
    repository.remove_receipt(report_id, user)


@app.get("/expense-reports/{report_id}")
def get_expense_report(report_id: ExpenseReportID, repository: Expenses, user: CurrentUser) -> ExpenseReport:
    return repository.get_report(report_id, user)


@admin.patch("/expense-reports/{report_id}/status")
def change_expense_status(
    report_id: ExpenseReportID, change: ExpenseStatusUpdate, repository: Expenses, user: CurrentUser,
) -> ExpenseReport:
    return repository.change_status(report_id, change, user)


class AccountingSummary(BaseModel):
    inflow: dict[str, str]
    outflow: dict[str, str]
    net: str
    net_by_method: dict[str, str]


@admin.get("/accounting/summary")
def accounting_summary(
    orders: Orders, expenses: Expenses, scope: ReportScope, method: PaymentMethod | None = None,
) -> AccountingSummary:
    payments = orders.collection_totals_paise(
        scope.restaurant_id, method=method, checked_out_from=scope.start, checked_out_before=scope.before,
    )
    total = sum(payments.values())
    expense_totals = expenses.reimbursed_totals_paise(scope.restaurant_id, date_from=scope.start, date_before=scope.before)
    outflow = sum(expense_totals.values())
    return AccountingSummary(
        inflow={**{method.value: format_rupees(amount) for method, amount in payments.items()}, "total": format_rupees(total)},
        outflow={**{key: format_rupees(value) for key, value in expense_totals.items()},
                 "total": format_rupees(outflow), "expenses": format_rupees(outflow)},
        net=format_rupees(total - outflow),
        net_by_method={**{key.value: format_rupees(amount - expense_totals[key.value]) for key, amount in payments.items()},
                       "total": format_rupees(total - outflow)},
    )


@app.patch("/orders/{order_id}/payments/upi-reference", dependencies=[Depends(require_order_access)])
def update_upi_reference(
    order_id: int, update: UpiReferenceUpdate, repository: Orders, user: CurrentUser
) -> UpiReferenceUpdate:
    return repository.update_upi_reference(
        order_id, update.upi_reference, user_id=user.id, is_admin=user.role == Role.ADMIN,
    )


@app.post(
    "/orders/{order_id}/payments/upi-reference-requests",
    dependencies=[Depends(require_order_access)],
    status_code=status.HTTP_201_CREATED,
)
def submit_upi_reference(
    order_id: int, submission: UpiReferenceSubmission, repository: Orders, user: CurrentUser
) -> UpiReferenceRequest:
    return repository.submit_upi_reference(order_id, submission.upi_reference, user_id=user.id)


@admin.patch("/orders/{order_id}/payments/upi-reference-requests/{request_id}")
def review_upi_reference(
    order_id: int, request_id: int, decision: UpiReferenceDecision, repository: Orders, user: CurrentUser
) -> UpiReferenceRequest:
    return repository.review_upi_reference(order_id, request_id, decision, user_id=user.id)


app.include_router(admin)
