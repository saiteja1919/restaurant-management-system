from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException, Request, status
from fastapi.responses import JSONResponse

from database import Base, create_database_engine
from menus import Menu, MenuInput, MenuRepository, MenuResourceNotFound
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


@app.post(
    "/restaurants/{restaurant_id}/menus/{menu_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def assign_menu_to_restaurant(restaurant_id: int, menu_id: int, repository: Menus) -> None:
    repository.assign_menu_to_restaurant(restaurant_id, menu_id)


@app.get("/restaurants/{restaurant_id}/menus")
def list_menus_by_restaurant(restaurant_id: int, repository: Menus) -> list[Menu]:
    return repository.list_menus_by_restaurant(restaurant_id)
