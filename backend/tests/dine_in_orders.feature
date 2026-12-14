@dine_in_orders
Feature: Take and settle orders by table

  Background:
    Given a captain is assigned to a restaurant with two tables and a menu

  Scenario: Place a table order and retrieve it by table or order ID
    Given the captain has opened an order at table 1
    Then the order is in progress with table number 1, an invoice number, and no customer details
    And table 1 and the order ID both show the saved order
    When the captain adds another item by order ID
    Then table 1 shows both order lines

  Scenario: Share the location invoice sequence between takeaway and dine-in orders
    Given the captain has placed a takeaway order at this location
    When the captain opens an order at table 1
    Then both orders have consecutive invoice numbers
    And the dine-in order keeps table number 1
    And the invoice number lookup shows the dine-in order
    When the captain places another takeaway order at this location
    Then its invoice number immediately follows the dine-in invoice number

  Scenario: Keep one active order per table
    Given the captain has opened an order at table 1
    When the captain tries to open an order at table 1
    Then the new order request returns 409
    And table 1 and the order ID both show the saved order
    When the captain tries to open an order at table 2
    Then the new order request returns 201

  Scenario: Transfer an in-progress order to a free table
    Given the captain has opened an order at table 1
    When the captain tries to transfer the order to table 2
    Then the transfer returns 204
    And the same order is now at table 2
    And the captain can open a new order at table 1

  Scenario: Reject a transfer to an occupied table
    Given the captain has opened an order at table 1
    When the captain tries to open an order at table 2
    Then the new order request returns 201
    When the captain tries to transfer the order to table 2
    Then the transfer returns 409
    And table 1 and the order ID both show the saved order
    And table 2 still shows its original order

  Scenario: Reject a transfer to a table outside the restaurant's table count
    Given the captain has opened an order at table 1
    When the captain tries to transfer the order to table 3
    Then the transfer returns 422
    And table 1 and the order ID both show the saved order

  Scenario: Reject a transfer after checkout
    Given the captain has opened an order at table 1
    When the captain checks out the table order with a balance due
    And the captain tries to transfer the order to table 2
    Then the transfer returns 409
    And table 1 still shows the checked-out order

  Scenario Outline: Reject a table number outside the restaurant's table count
    When the captain tries to open an order at table <number>
    Then the new order request returns 422

    Examples:
      | number |
      | 0      |
      | 3      |

  Scenario: Keep a checked-out table occupied until payment is recorded
    Given the captain has opened an order at table 1
    When the captain checks out the table order with a balance due
    Then table 1 still shows the checked-out order
    When the captain tries to open an order at table 1
    Then the new order request returns 409
    When the captain records full payment for the table order
    Then table 1 has no current order
    And the captain can open a new order at table 1

  Scenario: Release a table when a promo reduces the bill to zero
    Given the captain has opened an order at table 1
    When the captain applies a full discount and checks out the table order
    Then table 1 has no current order
    And the captain can open a new order at table 1

  Scenario: Release a table when its order is abandoned
    Given the captain has opened an order at table 1
    When the captain abandons the table order
    Then table 1 has no current order
    And the captain can open a new order at table 1

  Scenario: Show occupied tables for the selected restaurant
    Given the captain has opened an order at table 1
    And another restaurant has an occupied table
    Then the table grid lists the in-progress order at table 1
    And the captain cannot list the other restaurant's occupied tables
    When the captain checks out the table order with a balance due
    And an admin is blocked from reducing the restaurant table count to zero
    Then the table grid lists the checked-out order at table 1
    When the captain records full payment for the table order
    Then the table grid is empty

  Scenario: Rename an occupied table and show its name in order history
    Given the captain has opened an order at table 1
    When an admin renames table 1 to "Patio sofa"
    Then the captain sees "Patio sofa" for table 1 and its order
    And table 1 and the order ID both show the saved order

  Scenario: Delete a specific free table and keep the other table's number
    Given the captain has opened an order at table 1
    When an admin tries to delete table 1
    Then the table deletion returns 409
    When an admin tries to delete table 2
    Then the table deletion returns 204
    And the configured table numbers are 1
    When the captain tries to open an order at table 2
    Then the new order request returns 422

  Scenario: Choose an earlier table when reducing the count
    When an admin reduces the count to one by removing table 1
    Then the configured table numbers are 2
    When the captain tries to open an order at table 2
    Then the new order request returns 201
    When an admin increases the count to two
    Then the configured table numbers are 2,3

  Scenario: Reduce the count using the highest free table numbers by default
    When an admin increases the count to four
    And an admin reduces the count to two without choosing tables
    Then the configured table numbers are 1,2

  Scenario: Keep the table name in order history after deleting a table
    Given the captain has opened an order at table 1
    When an admin renames table 1 to "Window sofa"
    And the captain abandons the table order
    And an admin tries to delete table 1
    Then the table deletion returns 204
    And the configured table numbers are 2
    And the captain sees "Window sofa" for table 1 and its order

  Scenario: Read discounted billing amounts before and after checkout and payment
    Given the captain has opened an order at table 1
    When the captain applies a discount of 50.00
    Then billing details show the in-progress order with 149.00 due
    When the captain checks out the discounted order
    Then billing details show the checked-out order with 149.00 due
    When the captain records a card payment of 149.00
    Then billing details show the paid order and its payment
    And the captain still cannot edit the checked-out order

  Scenario: View a settled zero-balance order by ID
    Given the captain has opened an order at table 1
    When the captain applies a full discount and checks out the table order
    Then billing details show a settled zero balance without a payment
