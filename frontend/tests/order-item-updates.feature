@frontend @orders
Feature: Add items to an open order in one request
  Each saved addition has its own line ID.

  Background:
    Given I am signed in as a captain at Paneer House, Central
    And Central's menu offers Half and Full Paneer sandwiches

  Scenario Outline: Save a new line when staff add more of the same item
    Given I have opened an in-progress <order type> order with 2 Half Paneer sandwiches on line 101
    When I add 1 Half Paneer sandwich and save the draft
    Then the editor sends a batch with 1 Half Paneer sandwich
    When I add 2 more Half Paneer sandwiches and save again
    Then the editor sends a batch with 2 Half Paneer sandwiches
    And fetching the order returns 3 Half Paneer sandwich lines with separate IDs and quantities of 2, 1, and 2

    Examples:
      | order type |
      | dine-in    |
      | takeaway   |

  Scenario: Add a different portion as a new line
    Given I have opened an in-progress order with 2 Half Paneer sandwiches on line 101
    When I add 1 Full Paneer sandwich and save the draft
    Then the editor sends one request containing a single new Full Paneer sandwich entry with quantity 1
    And the order shows a new Full Paneer sandwich line and 2 Half Paneer sandwiches on line 101

  Scenario: Save another serving of an existing portion and a different portion together
    Given I have opened in-progress order 42 with 2 Half Paneer sandwiches on line 101 and 1 lemonade
    And the Paneer sandwich has menu item ID 18
    When I add 1 Half Paneer sandwich and 1 Full Paneer sandwich and save the draft
    Then the editor sends one POST request to "/orders/42/items/batch" with this body:
      """
      {
        "items": [
          { "menu_item_id": 18, "portion": "Half", "quantity": 1 },
          { "menu_item_id": 18, "portion": "Full", "quantity": 1 }
        ]
      }
      """
    And the response returns the IDs of the two newly saved lines
    And line 101 still has quantity 2 and the lemonade is unchanged

  Scenario: Keep the entire draft when any item cannot be saved
    Given I have opened an in-progress order with 2 Half Paneer sandwiches on line 101
    And I add 1 Half and 1 Full Paneer sandwich to the draft
    And the Full portion becomes unavailable before I save
    When I save the draft
    Then I see that the Full portion is unavailable
    And line 101 still has quantity 2 and the order has no Full Paneer sandwich line
    And both draft additions remain available to edit

  Scenario Outline: Reject an invalid request without applying any changes
    Given I have opened an in-progress order with 2 Half Paneer sandwiches on line 101
    When the batch request contains <invalid change>
    Then the API returns <status>
    And the saved order keeps its original items and quantities

    Examples:
      | invalid change      | status |
      | an empty items list  | 422    |
      | a zero quantity     | 422    |
      | an unavailable item | 422    |

  Scenario: Reject an addition after checkout
    Given I have opened an in-progress order with 2 Half Paneer sandwiches on line 101
    And the order is checked out before I save my draft additions
    When the editor submits the batch request
    Then the API returns 409
    And the finalized order keeps its original items and quantities
