@restaurant_menu_items
Feature: Menu items per restaurant

  Background:
    Given the "Central" and "Airport" restaurants both serve the "Lunch" menu
    And the "Lunch" menu has "Tikka" in "Starters" at "100.00" for Half and "180.00" for Full

  Scenario: List a restaurant's items with the menu each comes from
    Given "Central" also serves the "Drinks" menu with "Lassi" at "60.00"
    When I list the items served at "Central"
    Then I see "Tikka" from "Lunch" and "Lassi" from "Drinks"
    And every item is available

  Scenario: Change an item at one restaurant only
    When I change "Tikka" at "Airport" to "Airport Tikka" in "Grill" at "130.00" for Half
    Then "Airport" sells "Airport Tikka" in "Grill" at "130.00" for Half and "180.00" for Full
    And at "Airport" the changed fields are "name, category, prices" and the menu values are kept
    And "Central" sells "Tikka" in "Starters" at "100.00" for Half and "180.00" for Full

  Scenario: Orders use the restaurant's price
    Given "Tikka" at "Airport" costs "130.00" for Half
    When a takeaway order for one "Tikka" Half is placed at "Airport"
    Then the order line costs "130.00"
    When a takeaway order for one "Tikka" Half is placed at "Central"
    Then the order line costs "100.00"

  Scenario: Sending the menu values makes the item follow the menu again
    Given "Tikka" at "Airport" costs "130.00" for Half
    When I change "Tikka" at "Airport" to "Tikka" in "Starters" at "100.00" for Half
    Then "Tikka" has no changes at "Airport"

  Scenario: A change for all restaurants replaces each restaurant's own value
    Given "Tikka" at "Airport" is named "Airport Tikka"
    When the menu renames "Tikka" to "Paneer Tikka"
    Then "Central" sells "Paneer Tikka" in "Starters" at "100.00" for Half and "180.00" for Full
    And "Airport" sells "Paneer Tikka" in "Starters" at "100.00" for Half and "180.00" for Full

  Scenario: A price change for all restaurants replaces each restaurant's price for that portion
    Given "Tikka" at "Airport" costs "130.00" for Half
    When the menu changes the "Tikka" Half price to "110.00"
    Then "Airport" sells "Tikka" in "Starters" at "110.00" for Half and "180.00" for Full
    And "Central" sells "Tikka" in "Starters" at "110.00" for Half and "180.00" for Full

  Scenario: A change for all restaurants keeps details it did not touch
    Given "Tikka" at "Airport" costs "130.00" for Half
    And "Tikka" is "out_of_stock" at "Airport"
    When the menu renames "Tikka" to "Paneer Tikka"
    Then "Airport" sells "Paneer Tikka" in "Starters" at "130.00" for Half and "180.00" for Full
    And "Tikka" is "out_of_stock" at "Airport"

  Scenario: Add a portion at one restaurant only
    When I change "Tikka" at "Airport" to "Tikka" in "Starters" at "50.00" for Quarter
    Then "Airport" sells "Tikka" with prices "Half 100.00, Full 180.00, Quarter 50.00"
    And "Central" sells "Tikka" with prices "Half 100.00, Full 180.00"
    And a takeaway order for one "Tikka" Quarter at "Airport" is accepted
    And a takeaway order for one "Tikka" Quarter at "Central" is refused

  Scenario: Menu changes keep portions only a restaurant sells
    Given "Tikka" at "Airport" also comes as Quarter at "50.00"
    When the menu changes the "Tikka" Half price to "110.00"
    Then "Airport" sells "Tikka" with prices "Half 110.00, Full 180.00, Quarter 50.00"
    When I import "Tikka" at "150.00" for Half for the default menu only
    Then "Airport" sells "Tikka" with prices "Half 110.00, Full 180.00, Quarter 50.00"

  Scenario: Stop selling a portion only a restaurant sells
    Given "Tikka" at "Airport" also comes as Quarter at "50.00"
    When I change "Tikka" at "Airport" to "Tikka" in "Starters" at "100.00" for Half
    Then "Airport" sells "Tikka" with prices "Half 100.00, Full 180.00"

  Scenario: Reject an item the restaurant does not serve
    Given the "Drinks" menu with "Lassi" at "60.00" is not served at "Airport"
    When I change "Lassi" at "Airport" to "Lassi" in "Starters" at "70.00" for standard
    Then the request fails with 404 "Airport does not serve this item"

  Scenario: Keep the item unchanged while it is on an open order there
    Given a takeaway order for one "Tikka" Half is placed at "Airport"
    When I change "Tikka" at "Airport" to "Tikka" in "Starters" at "130.00" for Half
    Then the request fails with 409 "Cannot change “Tikka” at Airport while it is on an in-progress order or an unpaid bill there."
    When I change "Tikka" at "Central" to "Tikka" in "Starters" at "90.00" for Half
    Then "Central" sells "Tikka" in "Starters" at "90.00" for Half and "180.00" for Full

  Scenario: Removing a portion removes its restaurant price
    Given "Tikka" at "Airport" costs "130.00" for Half
    When the menu changes the "Tikka" portions to only Full at "200.00"
    Then "Tikka" has no changes at "Airport"

  Scenario: Out of stock at one restaurant
    When I mark "Tikka" "out_of_stock" at "Airport"
    Then "Tikka" is "out_of_stock" at "Airport"
    And "Tikka" is "available" at "Central"
    And a takeaway order for one "Tikka" Half at "Airport" fails with 409 "Tikka is out of stock."
    And a takeaway order for one "Tikka" Half at "Central" is accepted

  Scenario: Back in stock
    Given "Tikka" is "out_of_stock" at "Airport"
    When I mark "Tikka" "available" at "Airport"
    Then "Tikka" has no changes at "Airport"
    And a takeaway order for one "Tikka" Half at "Airport" is accepted

  Scenario: Discontinued at one restaurant
    When I mark "Tikka" "discontinued" at "Airport"
    Then "Airport" does not list "Tikka"
    And with discontinued items "Airport" lists "Tikka" as "discontinued"
    And a takeaway order for one "Tikka" Half at "Airport" fails with 422 "Menu item 1 is unavailable at this restaurant"
    And a takeaway order for one "Tikka" Half at "Central" is accepted

  Scenario: An open order blocks discontinuing but not running out
    Given a takeaway order for one "Tikka" Half is placed at "Airport"
    When I mark "Tikka" "discontinued" at "Airport"
    Then the request fails with 409 "Cannot discontinue “Tikka” at Airport while it is on an in-progress order or an unpaid bill there."
    When I mark "Tikka" "out_of_stock" at "Airport"
    Then "Tikka" is "out_of_stock" at "Airport"

  Scenario: Unassigning the menu forgets the restaurant's changes
    Given "Tikka" at "Airport" costs "130.00" for Half
    And "Tikka" is "discontinued" at "Airport"
    When the "Lunch" menu is unassigned from "Airport" and assigned again
    Then "Tikka" has no changes at "Airport"

  Scenario: Captains mark stock but cannot edit or discontinue
    Given "Tikka" at "Airport" is named "Airport Tikka"
    And a captain works at "Airport"
    Then the captain sees "Airport Tikka" at "Airport"
    And the captain can mark "Tikka" "out_of_stock" and then "available" at "Airport"
    And the captain gets 403 marking "Tikka" "discontinued" at "Airport"
    And the captain gets 403 changing "Tikka" at "Airport"

  Scenario: Captains do not see items discontinued at their restaurant
    Given "Tikka" is "discontinued" at "Airport"
    And a captain works at "Airport"
    Then the captain does not see "Tikka" at "Airport" even when asking for discontinued items
    And the captain gets 404 marking "Tikka" "available" at "Airport"

  Scenario: Change an item at several restaurants at once
    Given the "Lunch" menu is also served at "Mall"
    When I change "Tikka" at the restaurants "Airport, Mall" to "Spicy Tikka" at "150.00" for Half
    Then "Airport" sells "Spicy Tikka" in "Starters" at "150.00" for Half and "180.00" for Full
    And "Mall" sells "Spicy Tikka" in "Starters" at "150.00" for Half and "180.00" for Full
    And "Central" sells "Tikka" in "Starters" at "100.00" for Half and "180.00" for Full

  Scenario: Changes at several restaurants are all or nothing
    Given the "Lunch" menu is also served at "Mall"
    And a takeaway order for one "Tikka" Half is placed at "Mall"
    When I change "Tikka" at the restaurants "Airport, Mall" to "Spicy Tikka" at "150.00" for Half
    Then the request fails with 409 "Cannot change “Tikka” at Mall while it is on an in-progress order or an unpaid bill there."
    And "Tikka" has no changes at "Airport"

  Scenario: Discontinue an item at several restaurants at once
    Given the "Lunch" menu is also served at "Mall"
    When I mark "Tikka" "discontinued" at the restaurants "Airport, Mall"
    Then "Airport" does not list "Tikka"
    And "Mall" does not list "Tikka"
    And "Tikka" is "available" at "Central"

  Scenario: Add an item at every restaurant on the menu
    When I add "Lassi" to "Lunch" at every restaurant
    Then "Airport" lists "Lassi"
    And "Central" lists "Lassi"

  Scenario: Add an item only at some restaurants
    When I add "Lassi" to "Lunch" only at "Airport"
    Then "Airport" lists "Lassi"
    And "Central" does not list "Lassi"
    And with discontinued items "Central" lists "Lassi" as "discontinued"

  Scenario: Add an item only at a restaurant that does not serve the menu
    Given the "Mall" restaurant does not serve "Lunch"
    When I add "Lassi" to "Lunch" only at "Mall"
    Then the request fails with 422 "Choose restaurants that serve this menu"
    And the "Lunch" menu has no "Lassi"

  Scenario: Import changes for every restaurant
    Given "Tikka" at "Airport" costs "130.00" for Half
    When I import "Tikka" at "150.00" for Half for every restaurant
    Then "Airport" sells "Tikka" in "Starters" at "150.00" for Half and "180.00" for Full
    And "Central" sells "Tikka" in "Starters" at "150.00" for Half and "180.00" for Full
    And the menu has "Tikka" at "150.00" for Half

  Scenario: Import changes for chosen restaurants only
    When I import "Tikka" at "120.00" for Half for "Airport"
    Then "Airport" sells "Tikka" in "Starters" at "120.00" for Half and "180.00" for Full
    And "Central" sells "Tikka" in "Starters" at "100.00" for Half and "180.00" for Full
    And the menu has "Tikka" at "100.00" for Half

  Scenario: Import changes for the default menu only
    Given "Tikka" at "Airport" costs "130.00" for Half
    And "Tikka" is "out_of_stock" at "Central"
    When I import "Tikka" at "150.00" for Half for the default menu only
    Then the menu has "Tikka" at "150.00" for Half
    And "Airport" sells "Tikka" in "Starters" at "130.00" for Half and "180.00" for Full
    And "Central" sells "Tikka" in "Starters" at "100.00" for Half and "180.00" for Full
    And "Tikka" is "out_of_stock" at "Central"

  Scenario: Import changes for the default menu and chosen restaurants
    Given "Tikka" at "Airport" costs "130.00" for Half
    When I import "Tikka" at "150.00" for Half for the default menu and "Airport"
    Then the menu has "Tikka" at "150.00" for Half
    And "Airport" sells "Tikka" in "Starters" at "150.00" for Half and "180.00" for Full
    And "Central" sells "Tikka" in "Starters" at "100.00" for Half and "180.00" for Full

  Scenario: Import new items for chosen restaurants only
    When I import a new "Lassi" for "Airport"
    Then "Airport" lists "Lassi"
    And "Central" does not list "Lassi"
    And with discontinued items "Central" lists "Lassi" as "discontinued"

  Scenario: Import new items for the default menu only
    When I import a new "Lassi" for the default menu only
    Then "Airport" does not list "Lassi"
    And "Central" does not list "Lassi"
    And with discontinued items "Airport" lists "Lassi" as "discontinued"

  Scenario: Import for restaurants can add a portion there
    When I import "Tikka" at "150.00" for Quarter for "Airport"
    Then "Airport" sells "Tikka" with prices "Half 100.00, Full 180.00, Quarter 150.00"
    And "Central" sells "Tikka" with prices "Half 100.00, Full 180.00"

  Scenario: Import needs somewhere to apply the rows
    When I import "Tikka" at "150.00" for Half for nowhere
    Then the request fails with 422 "Choose the default menu or at least one restaurant"

  Scenario: Edit for all restaurants with each restaurant's own prices
    Given "Tikka" at "Central" costs "90.00" for Half
    When the menu renames "Tikka" to "Paneer Tikka" with "Airport" at "130.00" for Half and "Central" at the menu prices
    Then "Airport" sells "Paneer Tikka" in "Starters" at "130.00" for Half and "180.00" for Full
    And "Central" sells "Paneer Tikka" in "Starters" at "100.00" for Half and "180.00" for Full

  Scenario: Add an item for all restaurants with a restaurant's own price
    When I add "Lassi" to "Lunch" at every restaurant with "Airport" at "70.00"
    Then "Airport" sells "Lassi" at "70.00"
    And "Central" sells "Lassi" at "60.00"

  Scenario: Restaurant prices only for restaurants serving the menu
    Given the "Mall" restaurant does not serve "Lunch"
    When the menu renames "Tikka" to "Paneer Tikka" with "Mall" at "130.00" for Half and "Central" at the menu prices
    Then the request fails with 404 "Mall does not serve this item"

  Scenario: Add an item to the default menu only
    When I add "Lassi" to "Lunch" only at no restaurant
    Then "Airport" does not list "Lassi"
    And with discontinued items "Central" lists "Lassi" as "discontinued"

  Scenario: Remove an item from the default menu and chosen restaurants
    When I remove "Tikka" from the default menu and the restaurants "Airport"
    Then "Airport" does not list "Tikka"
    And "Tikka" is "available" at "Central"
    And "Tikka" is off the default menu
    And a restaurant that gets the "Lunch" menu later has "Tikka" as "discontinued"

  Scenario: Remove an item from the default menu only
    When I remove "Tikka" from the default menu only
    Then "Tikka" is "available" at "Airport"
    And "Tikka" is "available" at "Central"
    And "Tikka" is off the default menu

  Scenario: Put an item back on the default menu
    Given "Tikka" was removed from the default menu only
    When the menu puts "Tikka" back on the default menu
    Then a restaurant that gets the "Lunch" menu later has "Tikka" as "available"
