@takeaway_orders
Feature: Place and edit takeaway orders
  Captains take orders from a restaurant's assigned menus. Takeaway orders have no table.

  Background:
    Given the Central location of Paneer House uses the Lunch menu
    And Lunch offers a Paneer sandwich at ₹99.50 for Half and ₹175.00 for Full

  Scenario: Place and view a takeaway order for two Half paneer sandwiches
    When captains place a takeaway order at Central for two Half paneer sandwiches for customer "Anjali Rao"
    And captains view the saved order at Central by its pickup number
    Then the viewed order belongs to Central and is an in-progress takeaway order
    And the order contains two Half paneer sandwiches at ₹99.50 each
    And the order has customer name "Anjali Rao" and no phone number or email

  Scenario Outline: Provide either a phone number or an email with the customer name
    When captains place a takeaway order for "Anjali Rao" with customer <detail> "<value>"
    Then the saved order has name "Anjali Rao" and customer <detail> "<value>" with the other contact detail empty

    Examples:
      | detail | value              |
      | phone  | +919876543210      |
      | email  | anjali@example.com |

  @takeaway_customer_details
  Scenario: Correct customer details on a saved takeaway order
    Given Central has an in-progress takeaway order for two Half paneer sandwiches
    When captains submit this customer update
      """
      {"customer_name": "Anjali Shah", "customer_phone": "+919876543210", "customer_email": "anjali@example.com"}
      """
    Then the customer update succeeds with no response body
    And the saved order keeps its original pickup number and items
    And the saved customer is "Anjali Shah" with phone "+919876543210" and email "anjali@example.com"

  @takeaway_customer_details
  Scenario: Clear the saved email and retain the other customer details
    Given Central has an in-progress takeaway order for a customer with a phone and email
    When captains submit this customer update
      """
      {"customer_email": null}
      """
    Then the customer update succeeds with no response body
    And the saved order has name "Anjali Rao" and customer phone "+919876543210" with the other contact detail empty

  @takeaway_customer_details
  Scenario Outline: Reject an update that would clear the customer's name
    Given Central has an in-progress takeaway order for two Half paneer sandwiches
    When captains submit this customer update
      """
      {"customer_name": <name>, "customer_email": "anjali@example.com"}
      """
    Then the customer update is rejected with status 422
    When captains view the saved order at Central by its pickup number
    Then the order has customer name "Anjali Rao" and no phone number or email

    Examples:
      | name  |
      | null  |
      | "   " |

  @takeaway_customer_details
  Scenario: Reject a customer detail update on an abandoned order
    Given Central has an in-progress takeaway order for two Half paneer sandwiches
    When captains mark that order as abandoned with reason "Customer left before checkout"
    And captains submit this customer update
      """
      {"customer_name": "Anjali Shah"}
      """
    Then the customer update is rejected with status 409
    When captains view the saved order at Central by its pickup number
    Then the order has customer name "Anjali Rao" and no phone number or email

  Scenario: Assign pickup numbers independently for each restaurant location
    Given Central has an in-progress takeaway order for two Half paneer sandwiches
    And the Riverside location of Paneer House also uses the Lunch menu
    When captains place the first takeaway order at Riverside for customer "Anjali Rao"
    And captains place another takeaway order at Central for customer "Anjali Rao"
    Then the first order at each location has pickup number 1 and a distinct order ID
    And the second Central order has a higher pickup number than the first
    And viewing pickup number 1 at each location shows that location's order
    And the second Central pickup number cannot be found at Riverside

  Scenario Outline: Reject an invalid takeaway order request
    When captains try to place a takeaway order at Central with <invalid input>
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
    When captains add one Full paneer sandwich without a comment
    And captains remove the Half paneer sandwich line without a comment
    Then the order contains only one Full paneer sandwich at ₹175.00

  Scenario Outline: Reject changing a portion price used by an in-progress order
    Given Central has an in-progress takeaway order for two Half paneer sandwiches
    When captains try to change the Lunch price of a Half paneer sandwich to ₹110.00 through <menu update>
    Then the menu price update is rejected because the portion is in use
    And Lunch still lists the Half paneer sandwich at ₹99.50
    And the order contains two Half paneer sandwiches at ₹99.50 each

    Examples:
      | menu update          |
      | an individual update |
      | a batch update       |

  Scenario: Publish a price change when no order uses the portion
    When captains change the Lunch price of a Half paneer sandwich to ₹110.00
    Then Lunch immediately lists the Half paneer sandwich at ₹110.00

  Scenario: Abandon an order when the customer leaves before checkout
    Given Central has an in-progress takeaway order for two Half paneer sandwiches
    When captains mark that order as abandoned with reason "Customer left before checkout"
    And captains change the Lunch price of a Half paneer sandwich to ₹110.00
    Then the saved order is abandoned and keeps its original pickup number
    And the order contains two Half paneer sandwiches at ₹99.50 each
    And Lunch immediately lists the Half paneer sandwich at ₹110.00
    When captains place another takeaway order at Central for customer "Anjali Rao"
    Then the second Central order has a higher pickup number than the first

  @takeaway_abandonment_reason
  Scenario: Update the reason on an already abandoned takeaway order
    Given Central has an in-progress takeaway order for two Half paneer sandwiches
    When captains mark that order as abandoned with reason "Customer left before checkout"
    And captains view the saved order at Central by its pickup number
    Then the viewed order is abandoned and shows the reason "Customer left before checkout"
    When captains edit the abandonment reason to "Customer changed plans"
    And captains view the saved order at Central by its pickup number
    Then the viewed order is abandoned and shows the reason "Customer changed plans"
    And the saved order is abandoned and keeps its original pickup number
    And the order contains two Half paneer sandwiches at ₹99.50 each

  @takeaway_abandonment_reason
  Scenario Outline: Require a reason to abandon a takeaway order
    Given Central has an in-progress takeaway order for two Half paneer sandwiches
    When captains try to abandon the order with <reason input>
    Then the abandonment request is rejected as invalid
    When captains view the saved order at Central by its pickup number
    Then the viewed order belongs to Central and is an in-progress takeaway order

    Examples:
      | reason input             |
      | no request body          |
      | a missing reason         |
      | a reason of only spaces  |

  @takeaway_quantity
  Scenario Outline: Change the quantity of a saved menu item and portion directly
    Given Central has an in-progress takeaway order for two Half paneer sandwiches
    When captains change the Half paneer sandwich quantity to <quantity>
    Then the saved Half paneer sandwich has quantity <quantity> and keeps its original item ID and price

    Examples:
      | quantity |
      | 1        |
      | 3        |

  @takeaway_quantity
  Scenario: Reject a quantity change that uses an item from another order
    Given Central has an in-progress takeaway order for two Half paneer sandwiches
    When captains place another takeaway order at Central for customer "Ravi Shah"
    And captains try to change the first order using an item from the second order
    Then the item update is rejected and both orders keep their original items

  @takeaway_checkout
  Scenario: Finalize a bill from the remaining takeaway order lines
    Given Central has an in-progress takeaway order for two Half paneer sandwiches
    When captains add a Full paneer sandwich with quantity 1
    And captains remove the entire Half paneer sandwich entry
    And captains check out the order with total "175.00"
    Then the bill contains only one Full paneer sandwich and totals ₹175.00
    And the saved order is checked out and keeps its original pickup number
    And the order's stored status is checked out
    And captains cannot change or abandon the checked-out order

  @takeaway_checkout
  Scenario: Return the same bill when captains retry checkout after a menu price change
    Given Central has an in-progress takeaway order for two Half paneer sandwiches
    When captains check out the order with total "199.00"
    Then the bill totals ₹199.00
    When captains change the Lunch price of a Half paneer sandwich to ₹110.00
    Then retrying checkout with total "199.00" returns the original bill

  @takeaway_checkout
  Scenario: Save one bill when two checkout requests arrive together
    Given Central has an in-progress takeaway order for two Half paneer sandwiches
    When two checkout requests submit total "199.00" for the same order together
    Then both requests return the same saved bill for ₹199.00
    And the order's stored status is checked out

  @takeaway_checkout
  Scenario: Reject checkout for an abandoned takeaway order
    Given Central has an in-progress takeaway order for two Half paneer sandwiches
    When captains mark that order as abandoned with reason "Customer left before checkout"
    And captains check out the order with total "199.00"
    Then checkout is rejected
    And the saved order is abandoned and keeps its original pickup number

  @takeaway_checkout
  Scenario: Reject checkout for a takeaway order with no remaining lines
    Given Central has an in-progress takeaway order for two Half paneer sandwiches
    When captains remove the Half paneer sandwich line without a comment
    And captains check out the order with total "0.00"
    Then checkout is rejected
    When captains view the saved order at Central by its pickup number
    Then the viewed order belongs to Central and is an in-progress takeaway order

  @takeaway_checkout
  Scenario: Require an order total for checkout
    Given Central has an in-progress takeaway order for two Half paneer sandwiches
    When captains check out without an order total
    Then the checkout request is rejected as invalid
    When captains view the saved order at Central by its pickup number
    Then the viewed order belongs to Central and is an in-progress takeaway order

  @takeaway_checkout
  Scenario: Reject a checkout total that is stale after a quantity change
    Given Central has an in-progress takeaway order for two Half paneer sandwiches
    When captains change the Half paneer sandwich quantity to 1
    And captains check out the order with total "199.00"
    Then checkout is rejected
    When captains view the saved order at Central by its pickup number
    Then the viewed order belongs to Central and is an in-progress takeaway order

  @takeaway_checkout
  Scenario: Reject an invalid checkout amount
    Given Central has an in-progress takeaway order for two Half paneer sandwiches
    When captains check out the order with total "199.001"
    Then the checkout request is rejected as invalid
