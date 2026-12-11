import json

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

scenarios("menu_item_batch.feature")


@pytest.fixture
def menu_ids():
    return {}


@pytest.fixture
def item_ids():
    return {}


def new_item(name, prices=None):
    return {"name": name, "category": "Specials", "prices": prices or {"standard": "50.00"}}


def post_batch(client, menu_id, entries):
    return client.post(f"/menus/{menu_id}/items/batch", json={"items": entries})


def get_menu_items(client, menu_id):
    response = client.get(f"/menus/{menu_id}")
    assert response.status_code == 200
    return response.json()["items"]


@given(parsers.parse('the "{name}" menu exists'))
def register_menu(client, menu_ids, name):
    response = client.post("/menus", json={"name": name})
    assert response.status_code == 201
    menu_ids[name] = response.json()["id"]


@given(parsers.parse('"{menu}" already has the item "{name}" priced {prices}'))
def add_existing_item(client, menu_ids, item_ids, menu, name, prices):
    response = client.post(f"/menus/{menu_ids[menu]}/items", json=new_item(name, json.loads(prices)))
    assert response.status_code == 201
    item_ids[name] = response.json()["id"]


@when(parsers.parse('I save a batch of new items "{names}" to "{menu}"'), target_fixture="batch")
def save_new_items(client, menu_ids, names, menu):
    return post_batch(client, menu_ids[menu], [new_item(n) for n in names.split(", ")])


@when(
    parsers.parse(
        'I save a batch to "{menu}" that renames "{old}" to "{new}" priced {prices} and adds "{added}"'
    ),
    target_fixture="batch",
)
def save_mixed_batch(client, menu_ids, item_ids, menu, old, new, prices, added):
    entries = [{"id": item_ids[old], **new_item(new, json.loads(prices))}, new_item(added)]
    return post_batch(client, menu_ids[menu], entries)


@when(parsers.parse('I save the prices {prices} for "{name}" on "{menu}" in a batch'), target_fixture="batch")
def save_item_prices(client, menu_ids, item_ids, prices, name, menu):
    entry = {"id": item_ids[name], **new_item(name, json.loads(prices))}
    return post_batch(client, menu_ids[menu], [entry])


@when(parsers.parse('I save a batch to "{menu}" of new items {entries}'), target_fixture="batch")
def save_items_with_categories(client, menu_ids, menu, entries):
    items = [{**new_item(name), "category": category} for name, category in json.loads(entries)]
    return post_batch(client, menu_ids[menu], items)


@then(parsers.parse("the batch skips entries {skipped}"))
def verify_skipped(batch, skipped):
    assert batch.status_code == 200
    body = batch.json()
    assert body["skipped"] == json.loads(skipped)
    assert len(body["items"]) == body["created"]


@then(parsers.parse('"{menu}" has the items "{names}"'))
def verify_menu_names(client, menu_ids, menu, names):
    assert [i["name"] for i in get_menu_items(client, menu_ids[menu])] == names.split(", ")


@then(parsers.parse('"{name}" is still priced {prices} on "{menu}"'))
@then(parsers.parse('"{name}" is priced {prices} on "{menu}"'))
def verify_item_price(client, menu_ids, item_ids, name, prices, menu):
    (item,) = [i for i in get_menu_items(client, menu_ids[menu]) if i["id"] == item_ids[name]]
    assert item["prices"] == json.loads(prices)


@when(parsers.parse('I save a batch to "{menu}" whose second entry is {problem}'), target_fixture="batch")
def save_batch_with_bad_entry(client, menu_ids, item_ids, menu, problem):
    menu_id = menu_ids[menu]
    first = new_item("Samosa")
    if problem == "priced with repeated labels":
        # Raw JSON so the repeated key reaches the API.
        body = (
            '{"items": [' + json.dumps(first) + ', '
            '{"name": "Lassi", "category": "Drinks", "prices": {"Half": "50.00", "Half": "90.00"}}]}'
        )
        return client.post(
            f"/menus/{menu_id}/items/batch", content=body, headers={"Content-Type": "application/json"}
        )

    if problem == "missing a name":
        second = {"category": "Drinks", "prices": {"standard": "50.00"}}
    elif problem == "priced at -5":
        second = new_item("Lassi", {"standard": "-5"})
    elif problem == "an item from another menu":
        other = client.post("/menus", json={"name": "Dinner"}).json()["id"]
        foreign = client.post(f"/menus/{other}/items", json=new_item("Kebab")).json()["id"]
        second = {"id": foreign, **new_item("Kebab")}
    elif problem == "an unknown item ID":
        second = {"id": 999_999, **new_item("Ghost")}
    elif problem == "a repeat of the first entry":
        first = {"id": item_ids["Tea"], **new_item("Tea", {"standard": "45.00"})}
        second = {"id": item_ids["Tea"], **new_item("Tea", {"standard": "50.00"})}
    else:
        raise AssertionError(f"Unknown problem: {problem}")
    return post_batch(client, menu_id, [first, second])


@when(parsers.parse('I save an empty batch to "{menu}"'), target_fixture="batch")
def save_empty_batch(client, menu_ids, menu):
    return post_batch(client, menu_ids[menu], [])


@when(parsers.parse('I save a batch of new items "{names}" to an unknown menu'), target_fixture="batch")
def save_to_unknown_menu(client, names):
    return post_batch(client, 0, [new_item(n) for n in names.split(", ")])


@then(parsers.parse("the batch reports {created:d} created and {updated:d} updated"))
def verify_counts(batch, created, updated):
    assert batch.status_code == 200
    body = batch.json()
    assert (body["created"], body["updated"]) == (created, updated)
    assert len(body["items"]) == created + updated


@then(parsers.parse('"{menu}" lists the items "{names}" in that order'))
def verify_item_names(client, menu_ids, batch, menu, names):
    items = get_menu_items(client, menu_ids[menu])
    assert [item["name"] for item in items] == names.split(", ")
    assert [item["name"] for item in batch.json()["items"]] == names.split(", ")


@then(parsers.parse('"{name}" keeps its item ID and is priced {prices}'))
def verify_replaced_item(client, menu_ids, item_ids, batch, name, prices):
    (item,) = [i for i in batch.json()["items"] if i["name"] == name]
    original_id = next(iter(item_ids.values()))
    assert item["id"] == original_id
    assert item["prices"] == json.loads(prices)


@then(parsers.parse("the batch is rejected for entry {index:d}"))
def verify_rejected_entry(batch, index):
    assert batch.status_code == 422
    locations = [error["loc"] for error in batch.json()["detail"]]
    assert any(loc[:3] == ["body", "items", index] for loc in locations), locations


@then("the batch is rejected")
def verify_rejected(batch):
    assert batch.status_code == 422


@then(parsers.parse('"{menu}" still only has "{name}" priced {prices}'))
def verify_unchanged(client, menu_ids, item_ids, menu, name, prices):
    items = get_menu_items(client, menu_ids[menu])
    assert [(i["id"], i["name"], i["prices"]) for i in items] == [(item_ids[name], name, json.loads(prices))]


@then(parsers.parse('the API reports "{message}"'))
def verify_missing_menu(batch, message):
    assert batch.status_code == 404
    assert batch.json()["detail"] == message
