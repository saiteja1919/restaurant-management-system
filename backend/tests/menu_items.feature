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
