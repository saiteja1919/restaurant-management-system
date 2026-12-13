Feature: Record who checked out an order
  The finalized bill keeps the signed-in user's ID and the server's UTC checkout time.

  Scenario Outline: Record attribution at successful checkout
    Given I am signed in as the user assigned to the restaurant
    And the restaurant has an in-progress <order type> order
    When I successfully check out the order
    Then the finalized bill records my user ID and the server's checkout time

    Examples:
      | order type |
      | dine-in    |
      | takeaway   |

  Scenario: Preserve the original attribution on a retry
    Given an order has been checked out with a recorded user ID and checkout time
    When checkout is retried with the same amounts
    Then the backend returns the same finalized bill
    And its recorded user ID and checkout time stay the same

  Scenario: Record no attribution when checkout is rejected
    Given an in-progress order has a subtotal of 199.00
    When I try to check out with a subtotal of 175.00
    Then checkout is rejected
    And the order stays in progress with no finalized bill or checkout attribution

  Scenario: Preserve older bills with unknown attribution
    Given a bill was finalized before checkout attribution was available
    When the bill is read or its checkout is retried
    Then the saved bill is returned
    And its checkout user and time remain unknown

  Scenario: Show an admin the biller and time
    Given an order has been checked out with a recorded user ID and checkout time
    When an admin views the invoice in the order lists and billing details
    Then the responses include the recorded checkout time and the biller's name

  Scenario: Show the assigned captain the billing time
    Given an order has been checked out with a recorded user ID and checkout time
    When the assigned captain views the invoice in the order lists and billing details
    Then the responses include the recorded checkout time without the biller's identity
