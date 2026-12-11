@frontend @takeaway_orders
Feature: Start and manage takeaway orders
  Captains can start a takeaway order from a restaurant's assigned menus,
  then find it by its invoice number.

  Background:
    Given I am signed in as a captain at Paneer House, Central
    And Central uses the Lunch menu
    And Lunch offers a Paneer sandwich at ₹99.50 for Half and ₹175.00 for Full

  Scenario: Start a takeaway order with a selected menu item
    When I open takeaway orders for Central
    And I add two Half Paneer sandwiches to the draft
    And I start the takeaway order
    Then the order is saved as an in-progress takeaway order
    And the takeaway editor opens and shows its invoice number
    And the order contains two Half Paneer sandwiches at ₹99.50 each

  Scenario: Add optional customer details when starting an order
    When I open takeaway orders for Central
    And I add one Full Paneer sandwich to the draft
    And I enter customer name "Anjali Rao", phone "+919876543210" and email "anjali@example.com"
    And I start the takeaway order
    Then the order is saved with customer name "Anjali Rao", phone "+919876543210" and email "anjali@example.com"
    And I see its invoice number

  Scenario: Start an order without customer details
    When I open takeaway orders for Central
    And I add one Half Paneer sandwich to the draft
    And I start the takeaway order without customer details
    Then the order is saved as an in-progress takeaway order
    And the order has no customer details

  Scenario: Require at least one item before starting an order
    When I open takeaway orders for Central
    Then the start order action is unavailable while the draft is empty

  Scenario: Keep the draft available when saving fails
    When I open takeaway orders for Central
    And I add two Half Paneer sandwiches to the draft
    And starting the takeaway order fails because the service is unavailable
    Then I see an error explaining that the order could not be saved
    And the two Half Paneer sandwiches remain in the draft
    And I can retry starting the order

  Scenario: Find a saved order using its invoice number
    Given Central has an in-progress takeaway order for two Half Paneer sandwiches with invoice number 12
    When I look up takeaway order 12 at Central
    Then I see the saved order and its items
    And I see its invoice number and current status

  Scenario: Show when an invoice number does not exist at this location
    When I look up takeaway order 999 at Central
    Then I see that no order was found
    And I can enter another invoice number

  Scenario: Edit items on a saved takeaway order
    Given Central has an in-progress takeaway order for two Half Paneer sandwiches with invoice number 12
    When I look up takeaway order 12 at Central
    And I change the Half Paneer sandwich quantity to 3
    And I add one Full Paneer sandwich and save the new item
    And I remove the Half Paneer sandwich line
    And I reload the order page
    Then invoice 12 contains one Full Paneer sandwich at ₹175.00

  Scenario: Edit customer details and apply a promo code before checkout
    Given Central has an in-progress takeaway order for two Half Paneer sandwiches with invoice number 12
    And promo code "LUNCH50" gives a ₹50.00 discount
    When I look up takeaway order 12 at Central
    And I save "Anjali Rao" as the customer name
    And I apply promo code "LUNCH50"
    Then the order shows customer "Anjali Rao" and ₹149.00 due
    When I finalize the bill and record a cash payment
    Then the receipt for invoice 12 shows ₹149.00 received

  Scenario: Abandon a takeaway order from the editor
    Given Central has an in-progress takeaway order for two Half Paneer sandwiches with invoice number 12
    When I look up takeaway order 12 at Central
    And I abandon it with reason "Customer changed plans"
    Then I see the abandoned status and the saved reason
    And the order items and customer details can no longer be edited

  Scenario: Use the same location sequence for dine-in and takeaway orders
    Given the latest order at Central is a dine-in order with invoice number 12
    When I start a takeaway order at Central using the Lunch menu
    Then the takeaway order has invoice number 13
    When I look up invoice 12 from the takeaway screen at Central
    Then the editor opens the dine-in order with invoice number 12
