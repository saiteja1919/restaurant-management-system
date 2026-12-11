@menu_items
Feature: Menu item creation and editing

  Scenario: Create a menu item with portion prices
    Given the "Lunch" menu exists
    When I add a portion-priced item to "Lunch"
    Then "Lunch" contains the original item
    And the portion prices are stored in paise

  Scenario: Edit an item's details and portion prices
    Given the "Lunch" menu exists
    When I add a portion-priced item to "Lunch"
    And I rename the item, update its portion prices, and clear its description
    Then "Lunch" contains the updated item

  Scenario: Remove an item from a menu and later reuse it
    Given the "Lunch" menu exists
    And the "Dinner" menu exists
    When I add a portion-priced item to "Lunch"
    And I unassign the item
    Then "Lunch" has no items
    And the item is saved without a menu assignment
    When I assign the item to "Dinner"
    Then "Dinner" contains the original item
    And "Lunch" has no items

  Scenario Outline: Block changes while a shared menu item is on an active order
    Given the "Lunch" menu exists
    And the "Central" restaurant exists
    And the "North" restaurant exists
    And the "Lunch" menu is assigned to "Central"
    And the "Lunch" menu is assigned to "North"
    When I add a portion-priced item to "Lunch"
    And the item is on a <state> <type> order at "North"
    And I try to remove, edit, and batch edit the item
    Then the API rejects all changes because the item is on an active order
    And "Lunch" contains the original item

    Examples:
      | state       | type     |
      | in-progress | takeaway |
      | unpaid      | dine-in  |

  Scenario Outline: Discontinue and restore an item when only inactive references remain
    Given the "Lunch" menu exists
    And the "Central" restaurant exists
    And the "Lunch" menu is assigned to "Central"
    When I add a portion-priced item to "Lunch"
    And the item is on a <state> <type> order at "Central"
    And I discontinue the item
    Then "Lunch" has no items
    And "Lunch" lists the original item as discontinued for admins
    And the discontinued item cannot be ordered at "Central"
    And the order still contains its saved item reference
    When I restore the discontinued item
    Then "Lunch" contains the original item

    Examples:
      | state        | type     |
      | abandoned    | takeaway |
      | paid         | dine-in  |
      | zero-balance | dine-in  |
      | removed-line | takeaway |

  Scenario: Add a new item with the same details as a discontinued item
    Given the "Lunch" menu exists
    When I add a portion-priced item to "Lunch"
    And I discontinue the item
    Then I can import the same details as a new item with a different ID

  Scenario Outline: Accept items with one or several portion prices
    Given the "Lunch" menu exists
    When I submit an item to "Lunch" with prices <prices>
    Then "Lunch" contains an item with prices <saved_prices>

    Examples:
      | prices                                                      | saved_prices                                                |
      | {"standard":"99.50"}                                         | {"standard":"99.50"}                                         |
      | {"Small":"20.00","Half":"99.50","Full":"175.00","XL":"200.00"} | {"Small":"20.00","Half":"99.50","Full":"175.00","XL":"200.00"} |

  Scenario Outline: Default blank portion labels to standard
    Given the "Lunch" menu exists
    When I submit an item to "Lunch" with prices <prices>
    Then "Lunch" contains an item with prices <saved_prices>

    Examples:
      | prices                         | saved_prices                        |
      | {"":"99.50"}                    | {"standard":"99.50"}                 |
      | {"   ":"99.50","Full":"175.00"} | {"standard":"99.50","Full":"175.00"} |

  Scenario Outline: Reject invalid portion labels or prices
    Given the "Lunch" menu exists
    When I submit an item to "Lunch" with prices <prices>
    Then the API rejects the portion prices
    And "Lunch" has no items

    Examples:
      | prices                              |
      | {}                                  |
      | {"standard":""}                     |
      | {"standard":"   "}                  |
      | {"":"99.50","standard":"175.00"}   |
      | {"Half":"-1.00","Full":"175.00"}    |
      | {"Half":"99.505","Full":"175.00"}   |
      | {"Half":"99.50","Half":"175.00"}    |
      | {"Half":"99.50","half":"175.00"}    |
      | {"200 ml":"99.50","200   ml":"175.00"} |

  Scenario Outline: Reject duplicate portion labels when editing an item
    Given the "Lunch" menu exists
    When I add a portion-priced item to "Lunch"
    And I submit an edit with prices <prices>
    Then the API rejects the portion prices
    And "Lunch" contains the original item

    Examples:
      | prices                               |
      | {"Half":"99.50","Half":"175.00"}       |
      | {"Half":"99.50","half":"175.00"}       |
      | {"200 ml":"99.50","200   ml":"175.00"} |

  Scenario: Reject assignment to an unknown menu and keep the original assignment
    Given the "Lunch" menu exists
    When I add a portion-priced item to "Lunch"
    And I try to assign the item to an unknown menu
    Then the API reports "Menu not found"
    And "Lunch" contains the original item
