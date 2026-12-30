Feature: Optional bill charges

  Scenario Outline: Save charges and settle the final amount
    Given an in-progress <order_type> order with a subtotal of 199.00
    When packaging is set to "10.00" and delivery is set to "<delivery>"
    Then billing shows packaging "10.00", delivery "<delivery>", and amount due "<due>"
    When the bill is finalized and paid for "<due>"
    Then the saved bill retains its charges and cannot be edited

    Examples:
      | order_type | delivery | due    |
      | dine_in    | 0.00     | 209.00 |
      | takeaway   | 20.00    | 229.00 |

  Scenario Outline: Charges default to zero
    Given an in-progress <order_type> order with a subtotal of 199.00
    Then billing shows packaging "0.00", delivery "0.00", and amount due "199.00"
    When packaging is set to "10.00" and delivery is set to "0.00"
    And the charge fields are omitted from the update
    Then billing shows packaging "0.00", delivery "0.00", and amount due "199.00"

    Examples:
      | order_type |
      | dine_in    |
      | takeaway   |

  Scenario: Reject delivery charges on dine-in
    Given an in-progress dine_in order with a subtotal of 199.00
    When packaging is set to "10.00" and delivery is set to "20.00"
    Then the charge update is rejected with status 422
    And billing shows packaging "0.00", delivery "0.00", and amount due "199.00"

  Scenario: Apply promos only to the item subtotal
    Given an in-progress takeaway order with a subtotal of 199.00
    And a flat promo reduces the item subtotal by 50.00
    When packaging is set to "10.00" and delivery is set to "20.00"
    Then billing shows packaging "10.00", delivery "20.00", and amount due "179.00"
    When the bill is finalized and paid for "179.00"
    Then the saved bill retains its charges and cannot be edited

  Scenario Outline: Reject invalid charge amounts atomically
    Given an in-progress takeaway order with a subtotal of 199.00
    When packaging is set to "<packaging>" and delivery is set to "20.00"
    Then the charge update is rejected with status 422
    And billing shows packaging "0.00", delivery "0.00", and amount due "199.00"

    Examples:
      | packaging           |
      | -1.00               |
      | abc                 |
      | 1.001               |
      | 92233720368547758.08 |
