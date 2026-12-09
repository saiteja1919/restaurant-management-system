import json
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from database import Base, create_database_engine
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
from orders import (
    InvalidOrderItem,
    Order,
    OrderAbandonment,
    OrderBill,
    OrderCheckoutInput,
    OrderConflict,
    OrderCustomerUpdate,
    OrderItem,
    OrderItemAddition,
    OrderItemQuantityUpdate,
    OrderItemRemoval,
    OrderRepository,
    OrderResourceNotFound,
    TakeawayOrderInput,
)
from restaurants import Restaurant, RestaurantInput, RestaurantMenuRepository


@asynccontextmanager
async def lifespan(
    _: FastAPI,
) -> AsyncIterator[dict[str, RestaurantMenuRepository | MenuRepository | OrderRepository]]:
    engine = create_database_engine("sqlite:///restaurants.sqlite3")
    try:
        Base.metadata.create_all(engine)
        restaurants = RestaurantMenuRepository(engine)
        menus = MenuRepository(engine, restaurants)
        yield {
            "restaurant_repository": restaurants,
            "menu_repository": menus,
            "order_repository": OrderRepository(engine, menus),
        }
    finally:
        engine.dispose()


app = FastAPI(lifespan=lifespan)


def get_repository(request: Request) -> RestaurantMenuRepository:
    return request.state.restaurant_repository


Repository = Annotated[RestaurantMenuRepository, Depends(get_repository)]


@app.post("/restaurants", status_code=status.HTTP_201_CREATED)
def create_restaurant(restaurant: RestaurantInput, repository: Repository) -> Restaurant:
    return repository.create_restaurant(
        restaurant.name, restaurant.location, restaurant.table_count
    )


@app.get("/restaurants")
def list_restaurants(repository: Repository) -> list[Restaurant]:
    return repository.list_restaurants()


@app.get("/restaurants/{restaurant_id}")
def get_restaurant(restaurant_id: int, repository: Repository) -> Restaurant:
    restaurant = repository.get_restaurant(restaurant_id)
    if restaurant is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Restaurant not found")
    return restaurant


def get_menu_repository(request: Request) -> MenuRepository:
    return request.state.menu_repository


Menus = Annotated[MenuRepository, Depends(get_menu_repository)]


@app.exception_handler(MenuResourceNotFound)
async def menu_resource_not_found(_: Request, error: MenuResourceNotFound) -> JSONResponse:
    return JSONResponse(
        status_code=status.HTTP_404_NOT_FOUND, content={"detail": str(error)}
    )


@app.post("/menus", status_code=status.HTTP_201_CREATED)
def create_menu(menu: MenuInput, repository: Menus) -> Menu:
    return repository.create_menu(menu.name, menu.brand)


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


@app.post(
    "/menus/{menu_id}/items",
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(reject_repeated_portion_labels)],
)
def add_menu_item(menu_id: int, item: MenuItemInput, repository: Menus) -> MenuItem:
    return repository.add_menu_item(menu_id, item)


@app.post(
    "/menus/{menu_id}/items/batch",
    dependencies=[Depends(reject_repeated_portion_labels_in_batch)],
)
def save_menu_items(menu_id: int, batch: MenuItemBatch, repository: Menus) -> MenuItemBatchResult:
    """Add and update many items on a menu at once. Either every entry is saved or none are."""
    return repository.save_menu_items(menu_id, batch.items)


@app.get("/menus/{menu_id}")
def get_menu_with_items(menu_id: int, repository: Menus) -> MenuWithItems:
    return repository.get_menu_with_items(menu_id)


@app.patch("/menu-items/{item_id}", dependencies=[Depends(reject_repeated_portion_labels)])
def update_menu_item(item_id: int, changes: MenuItemUpdate, repository: Menus) -> MenuItem:
    return repository.update_menu_item(item_id, changes)


@app.post(
    "/restaurants/{restaurant_id}/menus/{menu_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def assign_menu_to_restaurant(restaurant_id: int, menu_id: int, repository: Menus) -> None:
    repository.assign_menu_to_restaurant(restaurant_id, menu_id)


@app.get("/restaurants/{restaurant_id}/menus")
def list_menus_by_restaurant(restaurant_id: int, repository: Menus) -> list[Menu]:
    return repository.list_menus_by_restaurant(restaurant_id)


def get_order_repository(request: Request) -> OrderRepository:
    return request.state.order_repository


Orders = Annotated[OrderRepository, Depends(get_order_repository)]


@app.exception_handler(OrderResourceNotFound)
async def order_resource_not_found(_: Request, error: OrderResourceNotFound) -> JSONResponse:
    return JSONResponse(status_code=status.HTTP_404_NOT_FOUND, content={"detail": str(error)})


@app.exception_handler(InvalidOrderItem)
async def invalid_order_item(_: Request, error: InvalidOrderItem) -> JSONResponse:
    return JSONResponse(
        status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, content={"detail": str(error)}
    )


@app.exception_handler(OrderConflict)
async def order_conflict(_: Request, error: OrderConflict) -> JSONResponse:
    return JSONResponse(status_code=status.HTTP_409_CONFLICT, content={"detail": str(error)})


@app.post("/restaurants/{restaurant_id}/orders", status_code=status.HTTP_201_CREATED)
def place_takeaway_order(restaurant_id: int, order: TakeawayOrderInput, repository: Orders) -> Order:
    return repository.place_order(restaurant_id, order)


@app.get("/restaurants/{restaurant_id}/orders/{pickup_number}")
def view_order_by_pickup(restaurant_id: int, pickup_number: int, repository: Orders) -> Order:
    return repository.get_order_by_pickup(restaurant_id, pickup_number)


@app.get("/orders/{order_id}")
def get_order(order_id: int, repository: Orders) -> Order:
    return repository.get_order(order_id)


@app.patch("/orders/{order_id}", status_code=status.HTTP_204_NO_CONTENT)
def update_order_customer(order_id: int, changes: OrderCustomerUpdate, repository: Orders) -> None:
    repository.update_customer(order_id, changes)


@app.post("/orders/{order_id}/items", status_code=status.HTTP_201_CREATED)
def add_order_item(order_id: int, item: OrderItemAddition, repository: Orders) -> OrderItem:
    return repository.add_item(order_id, item)


@app.patch("/orders/{order_id}/items/{line_id}")
def update_order_item_quantity(
    order_id: int, line_id: int, changes: OrderItemQuantityUpdate, repository: Orders
) -> OrderItem:
    return repository.update_quantity(order_id, line_id, changes.quantity)


@app.post("/orders/{order_id}/items/{line_id}/remove", status_code=status.HTTP_204_NO_CONTENT)
def remove_order_item(
    order_id: int, line_id: int, repository: Orders, removal: OrderItemRemoval | None = None
) -> None:
    repository.remove_item(order_id, line_id, removal.comment if removal else None)


@app.post("/orders/{order_id}/abandon", status_code=status.HTTP_204_NO_CONTENT)
def abandon_order(order_id: int, abandonment: OrderAbandonment, repository: Orders) -> None:
    repository.abandon_order(order_id, abandonment.reason)


@app.post("/orders/{order_id}/checkout")
def checkout_order(order_id: int, checkout: OrderCheckoutInput, repository: Orders) -> OrderBill:
    return repository.checkout_order(order_id, checkout.order_total)
