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
