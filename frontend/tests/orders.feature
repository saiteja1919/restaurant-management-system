@frontend @orders
Feature: Find and reopen saved orders from one place

  Background:
    Given I am a captain assigned to Central and Riverside
    And Central has a dine-in order with invoice number 1 and a takeaway order with invoice number 2
    And Riverside has a takeaway order with invoice number 1

  Scenario: See orders from all assigned locations
    Given Uptown has an in-progress takeaway order
    When I open Orders with All locations selected
    Then I see orders from Central and Riverside, each labeled with its location
    And I do not see Uptown's order
    When I choose the Takeaway filter
    Then I see only takeaway orders from Central and Riverside
    When I open Riverside's invoice 1 and choose Back to orders
    Then All locations and Takeaway are still selected

  Scenario: Filter a location's orders by type
    When I open Orders and select Central
    Then I see Central's invoices 2 and 1, newest first
    When I choose the Dine-in filter
    Then I see only Central's invoice 1
    When I choose the Takeaway filter
    Then I see only Central's invoice 2
    When I select Riverside
    Then I see only Riverside's takeaway invoice 1

  Scenario: Combine order type and status filters
    Given Central's takeaway invoice 2 is abandoned
    And Central has an in-progress takeaway order with invoice number 3
    When I open Orders and select Central
    And I choose the Takeaway filter and set Status to In progress
    Then I see only invoice 3
    When I set Status to Abandoned
    Then I see only invoice 2
    When I set Status to All statuses
    Then I see takeaway invoices 3 and 2, newest first

  Scenario: Filter settled orders separately from orders awaiting payment
    Given Central's dine-in invoice 1 is settled
    And Central's takeaway invoice 2 is checked out and awaiting payment
    When I open Orders and select Central
    And I set Status to Settled
    Then I see only invoice 1
    When I set Status to Awaiting payment
    Then I see only invoice 2
    When I set Status to Checked out (all)
    Then I see invoices 2 and 1

  Scenario: Return to the filtered list after opening a saved order
    Given Central has another takeaway order with invoice number 3
    When I open Orders, select Central, and choose Takeaway and In progress
    And I open invoice 2
    Then I can edit takeaway invoice 2
    When I go back to Orders
    Then Central, Takeaway, and In progress are still selected
    And I can open invoice 3

  Scenario: Open the original dine-in order after a table has been reused
    Given Central's dine-in invoice 1 has been settled
    And its table now has a different in-progress order
    When I open invoice 1 from the Orders view at Central
    Then I see the settled invoice 1
