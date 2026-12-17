@accounting
Feature: Report collected payments and correct UPI references
  The admin's Accounting view at /orders uses the reporting API to show finalized
  bills for dine-in and takeaway orders. Each row identifies the restaurant and
  invoice and shows the table for dine-in. All payment portions appear together
  under their invoice. Bills without a payment show their settlement status and
  balance due. The default page size is 50 invoices.

  Date filters use the recorded checkout time and the local dates selected in
  Accounting. Bills with an unknown checkout time are included when the date
  filter is cleared.

  Scenario: Restrict the accounting report to admins
    Given an admin and a captain are signed in
    When they each request the accounting report
    Then the admin can see finalized bills from all restaurants
    And the captain is refused access

  @accounting_split
  Scenario: Keep a split invoice together on a page of finalized bills
    Given Central has an older bill paid entirely in cash
    And a captain records a split bill with 100.00 cash, 150.00 UPI, and 100.00 card
    When the admin requests the accounting report with all methods and one invoice per page
    Then all three portions of the split bill are on the same page
    And Accounting has another page for the cash bill
    And the collection total is 700.00 with a payment count of 4
    And the payment method totals are 450.00 cash, 150.00 UPI, and 100.00 card

  @accounting_split
  Scenario: Filter by UPI and show the full split invoice
    Given a captain records a split bill with 100.00 cash, 150.00 UPI, and 100.00 card
    And the same location has another bill paid entirely in cash
    When the admin filters the report by that location and UPI
    Then all three portions of the split bill are on the same page
    And the collection total is 150.00 with a payment count of 1

  Scenario: Apply filters to the full set of matching payments
    Given several restaurants have payments recorded across several pages
    When an admin filters by restaurant and payment method
    Then only invoices matching the location and payment method filters are included
    And each included invoice shows its full payment breakdown
    And the results are paginated with the newest first
    And the payment count, totals by method, and overall total cover every matching payment

  @accounting_date
  Scenario: Filter finalized bills and collection totals by checkout date
    Given paid and unpaid bills span the boundaries of the same local checkout day
    When the admin filters Accounting to that day with one invoice per page
    Then the report shows only the bills checked out that day
    And every page shows a collection total of 700.00 from 350.00 cash and 350.00 UPI
    When the admin also filters by UPI
    Then the report shows the in-range UPI bill and 350.00 collected
    When the admin clears the date filter and selects all methods
    Then the report includes the bill with no recorded checkout time

  @accounting_date
  Scenario: Reject a checkout date range that ends before it starts
    When the admin requests an inverted checkout date range
    Then the report rejects the invalid range

  Scenario: Show finalized bills without a recorded payment
    Given invoice 14 is awaiting payment with 100.00 due
    And invoice 15 settled at checkout with zero due
    When an admin opens the accounting report with all payment methods selected
    Then invoice 14 shows Awaiting payment with 100.00 due
    And invoice 15 shows Settled with 0.00 due
    And neither invoice has a payment method or contributes to the payment count or totals
    When the admin filters by Cash
    Then neither invoice is shown

  Scenario Outline: Record an optional reference for a UPI payment
    Given a finalized bill is awaiting payment
    When staff record <payment> and enter a UPI reference
    Then Accounting shows the reference on the UPI row
    And only the UPI portion can carry the reference

    Examples:
      | payment                    |
      | a single UPI payment       |
      | a split payment with UPI   |

  Scenario: Add or correct a reference after payment
    Given a recorded UPI payment has a missing or incorrect reference
    When an admin saves a new reference from Accounting
    Then the report shows the new reference on that payment
    And the correction records who made it and when
    And the payment amount, method, and settlement remain unchanged

  @accounting_reference
  Scenario: A captain corrects a UPI reference on an assigned invoice
    Given the assigned captain settled an invoice using UPI with reference "UPI-WRONG"
    When the assigned captain changes the reference to "UPI-CORRECT"
    Then the paid invoice shows reference "UPI-CORRECT"
    And the edit records the captain and the edit time

  @accounting_reference
  Scenario: A captain cannot correct a UPI reference outside their locations
    Given the assigned captain settled an invoice using UPI with reference "UPI-WRONG"
    When a captain from a different location tries to change the reference
    Then the correction is refused and the invoice keeps reference "UPI-WRONG"

  @accounting_reference
  Scenario Outline: An admin reviews a missing UPI reference submitted by a captain
    Given the assigned captain settled an invoice using UPI with no reference
    When the captain submits "UPI-LATER" for review
    Then the request is pending in Accounting and the saved reference is empty
    And the captain cannot decide the request
    When the admin marks the request <decision>
    Then the review shows <decision> and the saved reference is <reference>
    And the invoice remains settled for the original amount

    Examples:
      | decision | reference |
      | approved | UPI-LATER |
      | rejected | empty     |

  Scenario: Accept a UPI payment without a reference
    Given a finalized bill is awaiting payment
    When staff record a UPI payment without entering a reference
    Then the payment settles the bill
    And Accounting lists the UPI payment with no reference
