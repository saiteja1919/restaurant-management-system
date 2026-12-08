@takeaway_orders
Feature: Place and edit takeaway orders
  Staff take orders from a restaurant's assigned menus. Takeaway orders have no table.

  Background:
    Given the Central location of Paneer House uses the Lunch menu
    And Lunch offers a Paneer sandwich at ₹99.50 for Half and ₹175.00 for Full

  Scenario: Place and view a takeaway order for two Half paneer sandwiches
    When staff place a takeaway order at Central for two Half paneer sandwiches for customer "Anjali Rao"
    And staff view the saved order at Central by its pickup number
    Then the viewed order belongs to Central and is an in-progress takeaway order
    And the order contains two Half paneer sandwiches at ₹99.50 each
    And the order has customer name "Anjali Rao" and no phone number or email

  Scenario Outline: Provide either a phone number or an email with the customer name
    When staff place a takeaway order for "Anjali Rao" with customer <detail> "<value>"
    Then the saved order has name "Anjali Rao" and customer <detail> "<value>" with the other contact detail empty

    Examples:
      | detail | value              |
      | phone  | +919876543210      |
      | email  | anjali@example.com |

  Scenario: Assign pickup numbers independently for each restaurant location
    Given Central has an in-progress takeaway order for two Half paneer sandwiches
    And the Riverside location of Paneer House also uses the Lunch menu
    When staff place the first takeaway order at Riverside for customer "Anjali Rao"
    And staff place another takeaway order at Central for customer "Anjali Rao"
    Then the first order at each location has pickup number 1 and a distinct order ID
    And the second Central order has a higher pickup number than the first
    And viewing pickup number 1 at each location shows that location's order
    And the second Central pickup number cannot be found at Riverside

  Scenario Outline: Reject an invalid takeaway order request
    When staff try to place a takeaway order at Central with <invalid input>
    Then the order request is rejected as invalid

    Examples:
      | invalid input                            |
      | an item from a menu Central does not use |
      | a Large portion of the Paneer sandwich  |
      | a quantity of zero                       |
      | no items                                 |
      | table number 1                           |
      | order type dine-in                       |
      | no customer name                         |
      | a customer name containing only spaces   |

  Scenario: Add and remove items without entering a comment
    Given Central has an in-progress takeaway order for two Half paneer sandwiches
    When staff add one Full paneer sandwich without a comment
    And staff remove the Half paneer sandwich line without a comment
    Then the order contains only one Full paneer sandwich at ₹175.00

  Scenario Outline: Reject changing a portion price used by an in-progress order
    Given Central has an in-progress takeaway order for two Half paneer sandwiches
    When staff try to change the Lunch price of a Half paneer sandwich to ₹110.00 through <menu update>
    Then the menu price update is rejected because the portion is in use
    And Lunch still lists the Half paneer sandwich at ₹99.50
    And the order contains two Half paneer sandwiches at ₹99.50 each

    Examples:
      | menu update          |
      | an individual update |
      | a batch update       |

  Scenario: Publish a price change when no order uses the portion
    When staff change the Lunch price of a Half paneer sandwich to ₹110.00
    Then Lunch immediately lists the Half paneer sandwich at ₹110.00

  Scenario: Abandon an order when the customer leaves before checkout
    Given Central has an in-progress takeaway order for two Half paneer sandwiches
    When staff mark that order as abandoned
    And staff change the Lunch price of a Half paneer sandwich to ₹110.00
    Then the saved order is abandoned and keeps its original pickup number
    And the order contains two Half paneer sandwiches at ₹99.50 each
    And Lunch immediately lists the Half paneer sandwich at ₹110.00
    When staff place another takeaway order at Central for customer "Anjali Rao"
    Then the second Central order has a higher pickup number than the first
