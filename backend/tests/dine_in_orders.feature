@dine_in_orders
Feature: Take and settle orders by table

  Background:
    Given a captain is assigned to a restaurant with two tables and a menu

  Scenario: Place a table order and retrieve it by table or order ID
    Given the captain has opened an order at table 1
    Then the order is in progress with table number 1 and no pickup number or customer details
    And table 1 and the order ID both show the saved order
    When the captain adds another item by order ID
    Then table 1 shows both order lines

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
