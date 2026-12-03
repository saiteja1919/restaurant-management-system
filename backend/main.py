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
    MenuItemInput,
    MenuItemUpdate,
    MenuRepository,
    MenuResourceNotFound,
    MenuWithItems,
)
from restaurants import Restaurant, RestaurantInput, RestaurantMenuRepository


@asynccontextmanager
async def lifespan(
    _: FastAPI,
) -> AsyncIterator[dict[str, RestaurantMenuRepository | MenuRepository]]:
    engine = create_database_engine("sqlite:///restaurants.sqlite3")
    try:
        Base.metadata.create_all(engine)
        restaurants = RestaurantMenuRepository(engine)
        yield {
            "restaurant_repository": restaurants,
            "menu_repository": MenuRepository(engine, restaurants),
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


async def reject_repeated_portion_labels(request: Request) -> None:
    try:
        # Keep JSON object pairs so repeated keys survive decoding.
        payload = json.loads(await request.body(), object_pairs_hook=tuple)
    except ValueError:
        return

    if not isinstance(payload, tuple):
        return

    prices = dict(payload).get("prices")
    if isinstance(prices, tuple) and len(prices) != len(dict(prices)):
        raise RequestValidationError(
            [
                {
                    "loc": ("body", "prices"),
                    "msg": "Portion labels must be unique",
                    "type": "value_error",
                }
            ]
        )


@app.post(
    "/menus/{menu_id}/items",
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(reject_repeated_portion_labels)],
)
def add_menu_item(menu_id: int, item: MenuItemInput, repository: Menus) -> MenuItem:
    return repository.add_menu_item(menu_id, item)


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
