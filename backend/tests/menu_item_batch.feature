@menu_item_batch
Feature: Batch saving of menu items

  Scenario: Add several items in one request
    Given the "Lunch" menu exists
    When I save a batch of new items "Tea, Paneer tikka, Naan" to "Lunch"
    Then the batch reports 3 created and 0 updated
    And "Lunch" lists the items "Tea, Paneer tikka, Naan" in that order

  Scenario: Add new items and replace existing ones together
    Given the "Lunch" menu exists
    And "Lunch" already has the item "Tea" priced {"standard":"40.00"}
    When I save a batch to "Lunch" that renames "Tea" to "Masala tea" priced {"Small":"30.00","Large":"55.00"} and adds "Samosa"
    Then the batch reports 1 created and 1 updated
    And "Lunch" lists the items "Masala tea, Samosa" in that order
    And "Masala tea" keeps its item ID and is priced {"Small":"30.00","Large":"55.00"}

  Scenario: Change one price and add a portion on the same item
    Given the "Lunch" menu exists
    And "Lunch" already has the item "Tea" priced {"standard":"40.00"}
    When I save the prices {"standard":"45.00","Large":"60.00"} for "Tea" on "Lunch" in a batch
    Then the batch reports 0 created and 1 updated
    And "Tea" keeps its item ID and is priced {"standard":"45.00","Large":"60.00"}
    And "Tea" is priced {"standard":"45.00","Large":"60.00"} on "Lunch"

  Scenario Outline: Skip new items that repeat a name and category
    Given the "Lunch" menu exists
    And "Lunch" already has the item "Tea" priced {"standard":"40.00"}
    When I save a batch to "Lunch" of new items <entries>
    Then the batch skips entries <skipped>
    And "Lunch" has the items "<items>"
    And "Tea" is still priced {"standard":"40.00"} on "Lunch"

    Examples:
      | entries                                   | skipped | items     |
      | [["Tea","Specials"],["Naan","Specials"]] | [0]     | Tea, Naan |
      | [["  tEA ","SPECIALS"]]                   | [0]     | Tea       |
      | [["Naan","Breads"],["naan","breads"]]   | [1]     | Tea, Naan |
      | [["Tea","Drinks"]]                       | []      | Tea, Tea  |

  Scenario: Compare new items with the names after replacements
    Given the "Lunch" menu exists
    And "Lunch" already has the item "Tea" priced {"standard":"40.00"}
    When I save a batch to "Lunch" that renames "Tea" to "Masala tea" priced {"standard":"45.00"} and adds "Tea"
    Then the batch reports 1 created and 1 updated
    And "Lunch" lists the items "Masala tea, Tea" in that order

  Scenario: The same item can be added to another menu
    Given the "Lunch" menu exists
    And the "Dinner" menu exists
    And "Lunch" already has the item "Tea" priced {"standard":"40.00"}
    When I save a batch of new items "Tea" to "Dinner"
    Then the batch reports 1 created and 0 updated

  Scenario Outline: Save nothing when any entry is invalid
    Given the "Lunch" menu exists
    And "Lunch" already has the item "Tea" priced {"standard":"40.00"}
    When I save a batch to "Lunch" whose second entry is <problem>
    Then the batch is rejected for entry 1
    And "Lunch" still only has "Tea" priced {"standard":"40.00"}

    Examples:
      | problem                      |
      | missing a name               |
      | priced at -5                 |
      | priced with repeated labels  |
      | an item from another menu    |
      | an unknown item ID           |
      | a repeat of the first entry  |

  Scenario: Reject an empty batch
    Given the "Lunch" menu exists
    When I save an empty batch to "Lunch"
    Then the batch is rejected

  Scenario: Reject a batch for an unknown menu
    When I save a batch of new items "Tea" to an unknown menu
    Then the API reports "Menu not found"
