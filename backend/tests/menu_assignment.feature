@menu_assignment
Feature: Menu creation and assignment

  Scenario: Create a branded menu
    When I create the "Café Menu" menu for the "Riverside" brand
    Then the API returns the created menu

  Scenario: Trim outer whitespace from saved menu details
    When I create the "  Lunch  Menu  " menu for the "  River Side  " brand
    Then the saved menu is named "Lunch  Menu" for the "River Side" brand

  Scenario: Share a menu between locations and keep another local
    Given the "Central" restaurant exists
    And the "Airport" restaurant exists
    And the "Lunch" menu exists
    And the "Weekend" menu exists
    When I assign the "Lunch" menu to "Central"
    And I assign the "Lunch" menu to "Airport"
    And I assign the "Weekend" menu to "Central"
    Then "Central" has the menus "Lunch, Weekend"
    And "Airport" has the menus "Lunch"

  Scenario: Retry a menu assignment
    Given the "Central" restaurant exists
    And the "Lunch" menu exists
    When I assign the "Lunch" menu to "Central"
    And I assign the "Lunch" menu to "Central"
    Then "Central" has the menus "Lunch"

  Scenario: Unassign a menu when it has no bills
    Given the "Central" restaurant exists
    And the "Lunch" menu exists
    And the "Lunch" menu is assigned to "Central"
    When I unassign the "Lunch" menu from "Central"
    Then "Central" has no assigned menus

  Scenario: Unassign a menu after its bill is paid
    Given the "Central" restaurant exists
    And the "Lunch" menu exists
    And the "Lunch" menu is assigned to "Central"
    And Central has a paid checked-out bill for a Lunch item
    When I unassign the "Lunch" menu from "Central"
    Then "Central" has no assigned menus

  Scenario: Keep a menu assigned while one of its bills is unpaid
    Given the "Central" restaurant exists
    And the "Lunch" menu exists
    And the "Lunch" menu is assigned to "Central"
    And Central has an unpaid checked-out bill for a Lunch item
    When I unassign the "Lunch" menu from "Central"
    Then the menu unassignment is rejected because a bill is pending
    And "Central" has the menus "Lunch"

  Scenario: Return an empty menu list for a restaurant with no assigned menus
    Given the "Central" restaurant exists
    Then "Central" has no assigned menus

  Scenario Outline: Reject an assignment when a resource is unknown
    Given the "Central" restaurant exists
    And the "Lunch" menu exists
    When I try to assign the "<menu>" menu to "<restaurant>"
    Then the API reports "<error>"

    Examples:
      | menu    | restaurant | error                |
      | Lunch   | Unknown    | Restaurant not found |
      | Unknown | Central    | Menu not found       |

  Scenario: List menus for an unknown restaurant
    When I request the menus of an unknown restaurant
    Then the API reports "Restaurant not found"
