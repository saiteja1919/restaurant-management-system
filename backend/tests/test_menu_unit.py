from unittest.mock import MagicMock, Mock, sentinel

import pytest
from pydantic import TypeAdapter, ValidationError
from sqlalchemy import Engine
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

import menus
from database import Base, SQLITE_INTEGER_MAX, create_database_engine
from orders import OrderConflict, OrderStatus, _OrderBillRow, _OrderItemRow, _OrderRow
from restaurants import RestaurantMenuRepository


ACTIVE_MENU = menus._MenuRow(is_archived=False)


@pytest.fixture
def menu_repository(monkeypatch):
    session = MagicMock(spec=menus.Session)
    session.__enter__.return_value = session
    session.get.return_value = ACTIVE_MENU
    monkeypatch.setattr(menus, "Session", Mock(return_value=session))

    restaurants = Mock(spec=RestaurantMenuRepository)
    restaurants.lock_restaurant.return_value = sentinel.restaurant
    repository = menus.MenuRepository(Mock(spec=Engine), restaurants)
    return repository, session, restaurants


@pytest.mark.parametrize("name", ["", "   "], ids=["empty", "whitespace"])
def test_menu_creation_requires_a_nonblank_name(name):
    with pytest.raises(ValidationError) as exc_info:
        menus.MenuInput(name=name)

    (error,) = exc_info.value.errors()
    assert error["loc"] == ("name",)


@pytest.mark.parametrize("brand", ["Riverside", None], ids=["branded", "unbranded"])
def test_create_menu_returns_saved_details(menu_repository, brand):
    repository, session, _ = menu_repository

    def assign_generated_id():
        row = session.add.call_args.args[0]
        row.id = 42

    session.flush.side_effect = assign_generated_id

    assert repository.create_menu("Lunch", brand) == menus.Menu(
        id=42, name="Lunch", brand=brand
    )


def test_assignment_saves_the_requested_restaurant_and_menu_pair(menu_repository):
    repository, session, restaurants = menu_repository

    repository.assign_menu_to_restaurant(10, 42)

    restaurants.lock_restaurant.assert_called_once_with(session, 10)
    row = session.add.call_args.args[0]
    assert (row.restaurant_id, row.menu_id) == (10, 42)
    session.commit.assert_called_once_with()


@pytest.mark.parametrize(
    "restaurant,menu,message",
    [
        (None, ACTIVE_MENU, "Restaurant not found"),
        (sentinel.restaurant, None, "Menu not found"),
    ],
    ids=["missing-restaurant", "missing-menu"],
)
def test_assignment_rejects_an_unknown_resource(menu_repository, restaurant, menu, message):
    repository, session, restaurants = menu_repository
    restaurants.lock_restaurant.return_value = restaurant
    session.get.return_value = menu

    with pytest.raises(menus.MenuResourceNotFound, match=message):
        repository.assign_menu_to_restaurant(10, 42)

    session.add.assert_not_called()


def test_assignment_accepts_a_duplicate_write_when_the_pair_exists(menu_repository):
    repository, session, _ = menu_repository
    session.commit.side_effect = IntegrityError(None, None, ValueError("Duplicate pair"))
    session.get.side_effect = [ACTIVE_MENU, sentinel.assignment]

    repository.assign_menu_to_restaurant(10, 42)

    session.rollback.assert_called_once_with()
    assert session.get.call_args.args[1] == (10, 42)


def test_assignment_propagates_a_failed_write_when_the_pair_is_missing(menu_repository):
    repository, session, _ = menu_repository
    failure = IntegrityError(None, None, ValueError("Assignment write rejected"))
    session.commit.side_effect = failure
    session.get.side_effect = [ACTIVE_MENU, None]

    with pytest.raises(IntegrityError) as exc_info:
        repository.assign_menu_to_restaurant(10, 42)

    assert exc_info.value is failure
    session.rollback.assert_called_once_with()


def test_menu_item_prices_round_trip_exactly():
    item = menus.MenuItemInput(
        name="Iced tea",
        category="Drinks",
        prices={"  200\t ml  ": "49.5", "500 ml": "92233720368547758.07"},
    )

    assert item.prices == {"200 ml": 4950, "500 ml": SQLITE_INTEGER_MAX}
    saved = menus.MenuItem(id=1, menu_id=1, **item.model_dump())
    assert saved.model_dump(mode="json")["prices"] == {
        "200 ml": "49.50",
        "500 ml": "92233720368547758.07",
    }


@pytest.mark.parametrize(
    "price", ["92233720368547758.08", 49.5], ids=["above-limit", "float"]
)
def test_menu_item_rejects_unsupported_price_values(price):
    with pytest.raises(ValidationError) as exc_info:
        menus.MenuItemInput(
            name="Iced tea", category="Drinks", prices={"Standard": price}
        )

    (error,) = exc_info.value.errors()
    assert error["loc"] == ("prices", "Standard")


def test_menu_item_rejects_labels_that_match_after_unicode_case_folding():
    with pytest.raises(ValidationError, match="Duplicate portion label") as exc_info:
        menus.MenuItemInput(
            name="Iced tea",
            category="Drinks",
            prices={"Straße  portion": "49.50", "STRASSE portion": "70.00"},
        )

    (error,) = exc_info.value.errors()
    assert error["loc"] == ("prices",)


def test_menu_item_update_rejects_null_prices():
    validator = TypeAdapter(menus.MenuItemUpdate)

    with pytest.raises(ValidationError) as exc_info:
        validator.validate_python({"prices": None})

    (error,) = exc_info.value.errors()
    assert error["loc"] == ("prices",)


def test_unassign_rejects_a_menu_used_by_an_unpaid_bill_and_keeps_assignment():
    engine = create_database_engine("sqlite:///:memory:")
    try:
        Base.metadata.create_all(engine)
        restaurants = RestaurantMenuRepository(engine)
        restaurant = restaurants.create_restaurant("Riverside", "Central", 12)
        repository = menus.MenuRepository(engine, restaurants)
        menu = repository.create_menu("Lunch")
        repository.assign_menu_to_restaurant(restaurant.id, menu.id)
        item = repository.add_menu_item(
            menu.id,
            menus.MenuItemInput(
                name="Soup", category="Starters", prices={"standard": "25.00"}
            ),
        )

        with Session(engine) as session, session.begin():
            order = _OrderRow(
                restaurant_id=restaurant.id,
                type="takeaway",
                status=OrderStatus.CHECKED_OUT,
                invoice_number=1,
                customer_name="Guest",
            )
            session.add(order)
            session.flush()
            session.add_all(
                [
                    _OrderBillRow(
                        order_id=order.id,
                        total="25.00",
                        discount="0.00",
                        amount_due="25.00",
                    ),
                    _OrderItemRow(
                        order_id=order.id,
                        menu_item_id=item.id,
                        portion="standard",
                        quantity=1,
                        unit_price_paise=2500,
                        removed=False,
                    ),
                ]
            )

        with pytest.raises(OrderConflict, match="unpaid bill"):
            repository.unassign_menu_from_restaurant(restaurant.id, menu.id)

        assert repository.list_menus_by_restaurant(restaurant.id) == [menu]
    finally:
        engine.dispose()


def test_discontinued_column_migration_preserves_existing_item_ids_and_status():
    engine = create_database_engine("sqlite:///:memory:")
    try:
        with engine.begin() as connection:
            connection.exec_driver_sql("CREATE TABLE menu_items (id INTEGER PRIMARY KEY, name TEXT NOT NULL)")
            connection.exec_driver_sql("INSERT INTO menu_items (id, name) VALUES (9, 'Soup')")

        menus.migrate_menu_items(engine)
        with engine.begin() as connection:
            assert connection.exec_driver_sql("SELECT id, name, is_discontinued FROM menu_items").one() == (9, "Soup", 0)
            connection.exec_driver_sql("UPDATE menu_items SET is_discontinued = 1 WHERE id = 9")

        menus.migrate_menu_items(engine)
        with engine.connect() as connection:
            assert connection.exec_driver_sql("SELECT id, name, is_discontinued FROM menu_items").one() == (9, "Soup", 1)
    finally:
        engine.dispose()
