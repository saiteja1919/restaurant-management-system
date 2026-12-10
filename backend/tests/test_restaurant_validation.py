import pytest
from pydantic import ValidationError
from sqlalchemy.exc import IntegrityError

from restaurants import RestaurantInput, RestaurantMenuRepository


@pytest.mark.parametrize(
    "table_count", [True, "12", 12.0], ids=["boolean", "string", "float"]
)
def test_restaurant_input_requires_an_integer_table_count(table_count):
    with pytest.raises(ValidationError) as exc_info:
        RestaurantInput(name="Riverside", location="Central", table_count=table_count)

    (error,) = exc_info.value.errors()
    assert error["loc"] == ("table_count",)
    assert error["type"] == "int_type"


def test_repository_rejects_negative_table_counts():
    repository = RestaurantMenuRepository("sqlite:///:memory:")
    try:
        repository.initialize()

        with pytest.raises(IntegrityError):
            repository.create_restaurant("Riverside", "Central", table_count=-1)

        assert repository.list_restaurants() == []
    finally:
        repository.close()


def test_repository_updates_and_trims_restaurant_details():
    repository = RestaurantMenuRepository("sqlite:///:memory:")
    try:
        repository.initialize()
        restaurant = repository.create_restaurant("Riverside", "Central", 12)

        updated = repository.update_restaurant(restaurant.id, " Cafe ", " North End ", 8)

        assert updated is not None
        assert updated.model_dump() == {
            "id": restaurant.id,
            "name": "Cafe",
            "location": "North End",
            "table_count": 8,
        }
        assert repository.get_restaurant(restaurant.id) == updated
        assert repository.update_restaurant(999, "Cafe", "North End", 8) is None
    finally:
        repository.close()
