from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException, Request, status

from restaurants import Restaurant, RestaurantInput, RestaurantMenuRepository


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[dict[str, RestaurantMenuRepository]]:
    repository = RestaurantMenuRepository("sqlite:///restaurants.sqlite3")
    try:
        repository.initialize()
        yield {"restaurant_repository": repository}
    finally:
        repository.close()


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
