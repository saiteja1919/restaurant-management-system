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
    Given Central's takeaway invoice 2 is cancelled
    And Central has an in-progress takeaway order with invoice number 3
    When I open Orders and select Central
    And I choose the Takeaway filter and set Status to In progress
    Then I see only invoice 3
    When I set Status to Cancelled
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

  @accounting
  Scenario: Give admins accounting tools in the shared order history
    Given an admin is signed in
    When the admin selects Accounting in the main navigation
    Then the shared order history opens at /orders with the heading Accounting
    And the admin can filter finalized bills by location and payment method
    And the admin can see collection totals and edit saved UPI references
    When the admin selects Order history within Accounting
    Then the admin can filter orders by type and status and open an invoice

  @accounting
  Scenario: Keep the Orders view for captains
    When I select Orders in the main navigation
    Then the shared order history opens at /orders with the heading Orders
    And I can open invoices from Central and Riverside
    And I do not see the accounting report or admin approvals

  @accounting
  Scenario: Show the full split payment in the Accounting overview
    Given a captain records 100.00 cash, 150.00 UPI, and 100.00 card for Central's invoice 1
    When an admin opens Accounting and selects All payment methods
    Then invoice 1 shows Cash 100.00, UPI 150.00, and Card 100.00 together
    And the invoice shows a total of 350.00
    And the totals at the top show 350.00 collected with a breakdown by method
    When the admin filters by UPI
    Then invoice 1 still shows all three portions
    And the filtered collection total at the top is 150.00 for UPI

  @accounting @accounting_date
  Scenario: Filter finalized bills and the top totals by checkout date
    Given Central has finalized bills on several local checkout dates
    When an admin opens Filters in Accounting and applies a From and To checkout date
    Then both dates are included in the range
    And the invoice list and collection totals reflect the selected checkout dates
    When the admin selects a payment method or opens the next page
    Then the selected checkout dates still apply

  @accounting
  Scenario: Apply and clear filters from the finalized bills toolbar
    Given an admin opens Finalized bills with no filters applied
    Then the toolbar shows one Filters button and no open filter fields
    When the admin opens Filters and chooses Central, UPI, and a checkout date range
    And the admin applies the filters
    Then the popup closes
    And location, payment method, and checkout dates each appear in an outlined chip beside Filters
    And each chip contains its value and its own clear button inside the outline
    When the admin removes the UPI filter using its clear button
    Then the location and checkout dates stay applied
    And the collection totals include all methods for that location and those dates

  @accounting
  Scenario: Correct a saved UPI reference from a captain's receipt
    Given Central's invoice 1 was paid by UPI with reference "UPI-WRONG"
    When I open its settled receipt from Orders and save "UPI-CORRECT"
    Then the receipt shows "UPI-CORRECT"
    And the invoice stays settled for the same amount

  @accounting
  Scenario: Submit a missing UPI reference from a captain's receipt
    Given Central's invoice 1 was paid by UPI without a reference
    When I open its settled receipt and submit "UPI-LATER" for approval
    Then the receipt shows the reference request as pending
    When an admin approves the request in Accounting
    Then the receipt shows "UPI-LATER" as the saved reference when I reopen it
