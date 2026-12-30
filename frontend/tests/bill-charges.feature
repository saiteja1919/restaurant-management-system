@frontend @orders
Feature: Optional charges while making a bill

  Scenario Outline: Packaging is optional for either order type
    Given I am editing an in-progress <order type> bill with a subtotal of ₹199.00
    When I choose "Additional charges"
    Then I can enter "Packaging charges (optional)"
    When I save a packaging charge of ₹10.00
    Then the bill shows packaging charges of ₹10.00 and ₹209.00 due
    And the saved charge remains after reloading the bill

    Examples:
      | order type |
      | dine-in    |
      | takeaway   |

  Scenario: Show delivery charges only for takeaway
    Given I am editing an in-progress takeaway bill with a subtotal of ₹199.00
    When I choose "Additional charges"
    And I save packaging charges of ₹10.00 and delivery charges of ₹20.00
    Then both charges appear separately and the amount due is ₹229.00
    When I open "Additional charges" for a dine-in bill
    Then no delivery charges field is shown

  Scenario: Leave or clear optional fields
    Given I am editing a bill with saved additional charges
    When I clear the charge fields and save
    Then no additional charges appear in the totals
    And I can finalize the bill without entering charges

  Scenario: Keep additional charges separate from promos
    Given a takeaway bill has a ₹199.00 subtotal and a ₹50.00 promo discount
    When I save packaging charges of ₹10.00 and delivery charges of ₹20.00
    Then the subtotal stays ₹199.00 and the discount stays ₹50.00
    And the amount due is ₹179.00

  Scenario: Reject invalid charges without losing the form
    Given I am editing additional charges
    When I enter a negative, nonnumeric, or over-precision amount
    Then the form explains that charges must be nonnegative rupee amounts with up to two decimal places
    And I can correct the amount before saving

  Scenario: Preserve saved charges when saving fails
    Given I am editing additional charges
    When the charge update fails
    Then I see the error and retain my entered amounts for retry
    And the saved bill totals remain unchanged

  Scenario: Lock and print charges after finalizing
    Given a takeaway bill has saved packaging and delivery charges
    When I finalize the bill
    Then additional charges can no longer be edited
    And the bill and receipt print each nonzero charge and the final amount including charges
