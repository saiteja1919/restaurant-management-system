@takeaway_orders
Feature: Place and edit takeaway orders
  Captains take orders from a restaurant's assigned menus. Takeaway orders have no table.

  Background:
    Given the Central location of Paneer House uses the Lunch menu
    And Lunch offers a Paneer sandwich at ₹99.50 for Half and ₹175.00 for Full

  Scenario: Place and view a takeaway order for two Half paneer sandwiches
    When captains place a takeaway order at Central for two Half paneer sandwiches for customer "Anjali Rao"
    And captains view the saved order at Central by its invoice number
    Then the viewed order belongs to Central and is an in-progress takeaway order
    And the order contains two Half paneer sandwiches at ₹99.50 each
    And the order has customer name "Anjali Rao" and no phone number or email

  @takeaway_customer_details
  Scenario Outline: Place and find a takeaway order without customer details
    When captains place a takeaway order with these customer fields
      """
      <customer fields>
      """
    And captains view the saved order at Central by its invoice number
    Then the viewed order belongs to Central and is an in-progress takeaway order
    And the order has no customer details
    And the stored customer name is null
    And looking up the order by its order ID returns the same order
    When captains submit this customer update
      """
      {"customer_name": "Anjali Shah", "customer_phone": "+919876543210", "customer_email": "anjali@example.com"}
      """
    Then the customer update succeeds with no response body
    And the saved order keeps its original invoice number and items
    And the saved customer is "Anjali Shah" with phone "+919876543210" and email "anjali@example.com"

    Examples:
      | customer fields                                                          |
      | {}                                                                       |
      | {"customer_name": null, "customer_phone": null, "customer_email": null}  |
      | {"customer_name": "   ", "customer_phone": "", "customer_email": "   "} |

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
    And the saved order keeps its original invoice number and items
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
  Scenario Outline: Clear the saved customer name and retain the contact details
    Given Central has an in-progress takeaway order for a customer with a phone and email
    When captains submit this customer update
      """
      {"customer_name": <name>}
      """
    Then the customer update succeeds with no response body
    And the saved order keeps its original invoice number and items
    And the saved name is empty and the order keeps its phone number and email
    And the stored customer name is null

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
    When captains view the saved order at Central by its invoice number
    Then the order has customer name "Anjali Rao" and no phone number or email

  Scenario: Assign invoice numbers independently for each restaurant location
    Given Central has an in-progress takeaway order for two Half paneer sandwiches
    And the Riverside location of Paneer House also uses the Lunch menu
    When captains place the first takeaway order at Riverside for customer "Anjali Rao"
    And captains place another takeaway order at Central for customer "Anjali Rao"
    Then the first order at each location has invoice number 1 and a distinct order ID
    And the second Central order has a higher invoice number than the first
    And viewing invoice number 1 at each location shows that location's order
    And the second Central invoice number cannot be found at Riverside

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
      | a numeric customer name                  |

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

  Scenario: Publish a price change when no active order uses the item
    When captains change the Lunch price of a Half paneer sandwich to ₹110.00
    Then Lunch immediately lists the Half paneer sandwich at ₹110.00

  Scenario: Abandon an order when the customer leaves before checkout
    Given Central has an in-progress takeaway order for two Half paneer sandwiches
    When captains mark that order as abandoned with reason "Customer left before checkout"
    And captains change the Lunch price of a Half paneer sandwich to ₹110.00
    Then the saved order is abandoned and keeps its original invoice number
    And the order contains two Half paneer sandwiches at ₹99.50 each
    And Lunch immediately lists the Half paneer sandwich at ₹110.00
    When captains place another takeaway order at Central for customer "Anjali Rao"
    Then the second Central order has a higher invoice number than the first

  @takeaway_abandonment_reason
  Scenario: Keep the original reason on an already abandoned takeaway order
    Given Central has an in-progress takeaway order for two Half paneer sandwiches
    When captains mark that order as abandoned with reason "Customer left before checkout"
    And captains view the saved order at Central by its invoice number
    Then the viewed order is abandoned and shows the reason "Customer left before checkout"
    When captains try to change the abandonment reason to "Customer changed plans"
    Then the repeated abandonment is rejected
    When captains view the saved order at Central by its invoice number
    Then the viewed order is abandoned and shows the reason "Customer left before checkout"
    And the saved order is abandoned and keeps its original invoice number
    And the order contains two Half paneer sandwiches at ₹99.50 each

  @takeaway_abandonment_reason
  Scenario Outline: Require a reason to abandon a takeaway order
    Given Central has an in-progress takeaway order for two Half paneer sandwiches
    When captains try to abandon the order with <reason input>
    Then the abandonment request is rejected as invalid
    When captains view the saved order at Central by its invoice number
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
    And the saved order is checked out and keeps its original invoice number
    And the order's stored status is checked out
    And captains cannot change or abandon the checked-out order

  @takeaway_checkout
  Scenario: Return the same bill when captains retry checkout after payment and a menu price change
    Given Central has an in-progress takeaway order for two Half paneer sandwiches
    When captains check out the order with total "199.00"
    Then the bill totals ₹199.00
    When captains record a "cash" payment of ₹199.00
    Then the payment response records "cash" for ₹199.00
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
    And the saved order is abandoned and keeps its original invoice number

  @takeaway_checkout
  Scenario: Reject checkout for a takeaway order with no remaining lines
    Given Central has an in-progress takeaway order for two Half paneer sandwiches
    When captains remove the Half paneer sandwich line without a comment
    And captains check out the order with total "0.00"
    Then checkout is rejected
    When captains view the saved order at Central by its invoice number
    Then the viewed order belongs to Central and is an in-progress takeaway order

  @takeaway_checkout
  Scenario: Require an order total for checkout
    Given Central has an in-progress takeaway order for two Half paneer sandwiches
    When captains check out without an order total
    Then the checkout request is rejected as invalid
    When captains view the saved order at Central by its invoice number
    Then the viewed order belongs to Central and is an in-progress takeaway order

  @takeaway_checkout
  Scenario: Reject a checkout total that is stale after a quantity change
    Given Central has an in-progress takeaway order for two Half paneer sandwiches
    When captains change the Half paneer sandwich quantity to 1
    And captains check out the order with total "199.00"
    Then checkout is rejected
    When captains view the saved order at Central by its invoice number
    Then the viewed order belongs to Central and is an in-progress takeaway order

  @takeaway_checkout
  Scenario: Reject an invalid checkout amount
    Given Central has an in-progress takeaway order for two Half paneer sandwiches
    When captains check out the order with total "199.001"
    Then the checkout request is rejected as invalid

  @takeaway_payment
  Scenario Outline: Settle a finalized takeaway bill with one payment method
    Given Central has a finalized takeaway bill for ₹199.00
    When captains record a "<method>" payment of ₹199.00
    Then the payment response records "<method>" for ₹199.00
    And retrying the payment returns the same record without saving a duplicate

    Examples:
      | method |
      | card   |
      | upi    |
      | cash   |

  @takeaway_payment
  Scenario: Settle a finalized takeaway bill using cash and UPI
    Given Central has a finalized takeaway bill for ₹199.00
    When captains record a split payment of ₹50.00 cash and ₹149.00 UPI
    Then the bill is settled with both split payment amounts

  @takeaway_payment
  Scenario: Keep the original discount when a duplicate promo code is rejected
    Given Central has an in-progress takeaway order for two Half paneer sandwiches
    And an admin registered promo code "LUNCH50" for a ₹50.00 discount
    When an admin tries to register promo code "LUNCH50" for a ₹25.00 discount
    Then the promo registration is rejected with status 409
    When captains set the promo code to "LUNCH50"
    Then the order subtotal is ₹199.00 with ₹50.00 off and ₹149.00 due

  @takeaway_payment
  Scenario Outline: Reject promo code registration with an invalid discount amount
    When an admin tries to register promo code "LUNCH" for a ₹<discount> discount
    Then the promo registration is rejected with status 422

    Examples:
      | discount             |
      | 0.00                 |
      | 92233720368547758.08 |

  @takeaway_payment
  Scenario: Finalize an order with its selected promo and collect the discounted amount
    Given Central has an in-progress takeaway order for two Half paneer sandwiches
    And an admin registered promo code "LUNCH50" for a ₹50.00 discount
    When captains set the promo code to "LUNCH50"
    Then the order subtotal is ₹199.00 with ₹50.00 off and ₹149.00 due
    When captains check out the order with subtotal "199.00" and amount due "149.00"
    Then the finalized bill shows promo "LUNCH50" with ₹50.00 off and ₹149.00 due
    When captains record a "upi" payment of ₹149.00
    Then the payment response records "upi" for ₹149.00

  @takeaway_payment
  Scenario: Keep the active discount when a replacement code is unknown
    Given Central has an in-progress takeaway order for two Half paneer sandwiches
    And an admin registered promo code "LUNCH50" for a ₹50.00 discount
    And captains have applied the promo code "LUNCH50"
    When captains set the promo code to "UNKNOWN"
    Then the promo request is rejected with status 422
    When captains check out the order with subtotal "199.00" and amount due "149.00"
    Then the finalized bill shows promo "LUNCH50" with ₹50.00 off and ₹149.00 due

  @takeaway_payment
  Scenario Outline: Lock the order and its selected promo at checkout
    Given Central has an in-progress takeaway order for two Half paneer sandwiches
    And an admin registered promo code "LUNCH50" for a ₹50.00 discount
    And an admin registered promo code "LUNCH25" for a ₹25.00 discount
    And captains have applied the promo code "LUNCH50"
    When captains check out the order with subtotal "199.00" and amount due "149.00"
    Then the bill totals ₹199.00
    And captains cannot change or abandon the checked-out order
    When captains set the promo code to <code>
    Then the promo request is rejected with status 409
    And retrying checkout with subtotal "199.00" and amount due "149.00" returns the original bill

    Examples:
      | code      |
      | null      |
      | "LUNCH25" |

  @takeaway_payment
  Scenario: Reject applying the first promo after checkout
    Given Central has a finalized takeaway bill for ₹199.00
    And an admin registered promo code "LUNCH50" for a ₹50.00 discount
    When captains set the promo code to "LUNCH50"
    Then the promo request is rejected with status 409

  @takeaway_payment
  Scenario Outline: Change the active promo code on an in-progress order
    Given Central has an in-progress takeaway order for two Half paneer sandwiches
    And an admin registered promo code "LUNCH50" for a ₹50.00 discount
    And an admin registered promo code "LUNCH25" for a ₹25.00 discount
    And captains have applied the promo code "LUNCH50"
    When captains set the promo code to <code>
    Then the order subtotal is ₹199.00 with ₹<discount> off and ₹<due> due

    Examples:
      | code      | discount | due    |
      | "LUNCH25" | 25.00    | 174.00 |
      | null      | 0.00     | 199.00 |

  @takeaway_payment
  Scenario: Reapply a promo code after removing it
    Given Central has an in-progress takeaway order for two Half paneer sandwiches
    And an admin registered promo code "LUNCH50" for a ₹50.00 discount
    And captains have applied the promo code "LUNCH50"
    When captains set the promo code to null
    Then the order subtotal is ₹199.00 with ₹0.00 off and ₹199.00 due
    When captains set the promo code to "LUNCH50"
    Then the order subtotal is ₹199.00 with ₹50.00 off and ₹149.00 due

  @takeaway_payment
  Scenario: Keep the full amount due when an invalid code is submitted after removal
    Given Central has an in-progress takeaway order for two Half paneer sandwiches
    And an admin registered promo code "LUNCH50" for a ₹50.00 discount
    And captains have applied the promo code "LUNCH50"
    When captains set the promo code to null
    Then the order subtotal is ₹199.00 with ₹0.00 off and ₹199.00 due
    When captains set the promo code to "UNKNOWN"
    Then the promo request is rejected with status 422
    When captains check out the order with total "199.00"
    Then the finalized bill shows promo null with ₹0.00 off and ₹199.00 due

  @takeaway_payment
  Scenario: Finalize the amount due after items change on a discounted order
    Given Central has an in-progress takeaway order for two Half paneer sandwiches
    And an admin registered promo code "LUNCH199" for a ₹199.00 discount
    When captains set the promo code to "LUNCH199"
    Then the order subtotal is ₹199.00 with ₹199.00 off and ₹0.00 due
    When captains change the Half paneer sandwich quantity to 3
    And captains check out the order with subtotal "298.50" and amount due "99.50"
    Then the finalized bill shows promo "LUNCH199" with ₹199.00 off and ₹99.50 due
    When captains record a "cash" payment of ₹99.50
    Then the payment response records "cash" for ₹99.50

  @takeaway_payment
  Scenario: Settle a fully discounted bill at checkout without recording a payment
    Given Central has an in-progress takeaway order for two Half paneer sandwiches
    And an admin registered promo code "LUNCH199" for a ₹199.00 discount
    When captains set the promo code to "LUNCH199"
    Then the order subtotal is ₹199.00 with ₹199.00 off and ₹0.00 due
    When captains check out the order with subtotal "199.00" and amount due "0.00"
    Then the finalized bill shows promo "LUNCH199" with ₹199.00 off and ₹0.00 due
    And the bill is settled without a payment record
    And retrying checkout with subtotal "199.00" and amount due "0.00" returns the original bill

  @takeaway_checkout
  Scenario: Reject a stale amount due after the promo changes
    Given Central has an in-progress takeaway order for two Half paneer sandwiches
    And an admin registered promo code "LUNCH50" for a ₹50.00 discount
    And an admin registered promo code "LUNCH25" for a ₹25.00 discount
    And captains have applied the promo code "LUNCH50"
    When captains set the promo code to "LUNCH25"
    Then the order subtotal is ₹199.00 with ₹25.00 off and ₹174.00 due
    When captains check out the order with subtotal "199.00" and amount due "149.00"
    Then checkout is rejected
    When captains check out the order with subtotal "199.00" and amount due "174.00"
    Then the finalized bill shows promo "LUNCH25" with ₹25.00 off and ₹174.00 due

  @takeaway_checkout
  Scenario: Require the amount due when an order has a promo code
    Given Central has an in-progress takeaway order for two Half paneer sandwiches
    And an admin registered promo code "LUNCH50" for a ₹50.00 discount
    And captains have applied the promo code "LUNCH50"
    When captains check out the order with total "199.00"
    Then the checkout request is rejected as invalid
    When captains view the saved order at Central by its invoice number
    Then the viewed order belongs to Central and is an in-progress takeaway order

  @takeaway_payment
  Scenario Outline: Reject a payment that cannot settle the finalized bill
    Given Central has a finalized takeaway bill for ₹199.00
    When captains submit this payment
      """
      <payment>
      """
    Then the payment request is rejected with status <status>
    When captains record a "cash" payment of ₹199.00
    Then the payment response records "cash" for ₹199.00

    Examples:
      | payment                                         | status |
      | {"method": "cash", "amount": "198.99"}          | 409    |
      | {"method": "cash", "amount": "199.01"}          | 409    |
      | {"method": "cash", "amount": "0.00"}            | 422    |
      | {"method": "cheque", "amount": "199.00"}        | 422    |
      | {"method": ["cash", "upi"], "amount": "199.00"} | 422    |
      | {"amount": "199.00"}                            | 422    |

  @takeaway_payment
  Scenario: Reject a different payment for an already settled bill
    Given Central has a finalized takeaway bill for ₹199.00
    When captains record a "cash" payment of ₹199.00
    Then the payment response records "cash" for ₹199.00
    When captains record a "upi" payment of ₹199.00
    Then the payment request is rejected with status 409

  @takeaway_payment
  Scenario: Reject payment before checkout
    Given Central has an in-progress takeaway order for two Half paneer sandwiches
    When captains record a "cash" payment of ₹199.00
    Then the payment request is rejected with status 409
    When captains view the saved order at Central by its invoice number
    Then the viewed order belongs to Central and is an in-progress takeaway order
