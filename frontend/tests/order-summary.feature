@frontend @orders
Feature: View the order summary

  Scenario Outline: Combine matching saved entries in the order summary
    Given an open <order type> order has two saved Half Paneer sandwich entries at 99.50 with quantities 2 and 1
    And the order has one saved Full Paneer sandwich entry at 175.00
    When I open the order
    Then the Order summary shows one row for 3 Half Paneer sandwiches at 99.50 each
    And it shows a separate row for 1 Full Paneer sandwich at 175.00

    Examples:
      | order type |
      | dine-in    |
      | takeaway   |

  Scenario: Show different saved unit prices on separate rows
    Given an order has 2 Half Paneer sandwiches saved at 99.50 each and 1 saved at 110.00
    When I open the order
    Then the Order summary shows 2 Half Paneer sandwiches at 99.50 each
    And it shows 1 Half Paneer sandwich at 110.00 on a separate row

  Scenario: Remove one saved entry from a summary row
    Given an open order has two saved Half Paneer sandwich entries at 99.50 with quantities 2 and 1
    When I open Manage entries for the Half Paneer sandwich row
    And I remove the saved entry with quantity 1
    Then the Order summary shows one row for 2 Half Paneer sandwiches
    And the saved entry with quantity 2 remains on the order

  Scenario: Use the same grouping on the receipt
    Given a settled order has two saved Half Paneer sandwich entries at 99.50 with quantities 2 and 1
    When I open the receipt
    Then the receipt shows one row for 3 Half Paneer sandwiches totaling 298.50
