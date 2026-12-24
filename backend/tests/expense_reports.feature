@expenses
Feature: Submit and reimburse restaurant expense reports
  Admins and captains log expenses they paid for a restaurant. Each report
  records the restaurant, an expense label, the amount, spend method, and submitter.
  A receipt photo is optional.
  Admins review reports from the invoice list in Accounting.
  Accounting summarizes customer collections, expense reimbursements, and net
  cash flow for the selected location and date range.

  Scenario Outline: Submit a restaurant expense for review
    Given a signed-in <role> can log expenses for "Riverside"
    When they submit a "Cleaning supplies" expense of 450.00 for "Riverside"
    Then the report records "Riverside", "Cleaning supplies", and 450.00
    And the report identifies the signed-in user as the submitter
    And the report status is In review

    Examples:
      | role    |
      | admin   |
      | captain |

  Scenario Outline: Reject an incomplete or invalid expense
    Given a signed-in captain is allocated to "Riverside"
    When the captain submits an expense with <issue> and all other fields are valid
    Then the submission identifies the invalid field
    And no expense report is created

    Examples:
      | issue                     |
      | a missing restaurant      |
      | a blank expense label     |
      | a missing amount          |
      | a nonnumeric amount       |
      | a zero amount             |
      | a negative amount         |

  Scenario: A captain submits expenses only for allocated restaurants
    Given a signed-in captain is allocated to "Riverside" only
    When the captain tries to submit a valid expense for "Hilltop"
    Then the submission is refused
    And no expense report is created

  Scenario: A captain sees only their own submitted reports
    Given two captains and an admin have each submitted an expense for "Riverside"
    When one captain opens their expense report list
    Then the list contains only the report they submitted
    And the captain can open their report and see its current status

  Scenario Outline: A captain cannot open another submitter's expense report
    Given a captain is allocated to "Riverside"
    And <submitter> submitted an expense for "Riverside"
    When the captain requests that report directly
    Then access is refused

    Examples:
      | submitter       |
      | another captain |
      | an admin        |

  Scenario: Admins see all expense reports in the Accounting invoice list
    Given these are the submitted expense reports
      | restaurant | submitter       | label             | amount | status     |
      | Riverside  | a captain       | Cleaning supplies | 450.00 | In review  |
      | Riverside  | an admin        | Taxi fare         | 320.00 | Reimbursed |
      | Hilltop    | another captain | Kitchen supplies  | 825.00 | Approved   |
    When an admin opens the invoice list in Accounting
    Then all three expense reports appear with their restaurant, submitter, label, amount, and status
    And the admin can open each report from the list

  Scenario: Paginate visible expense reports newest first
    Given a captain submitted 21 expenses at Riverside and other reports exist at both locations
    When the admin and that captain page through expense reports for Riverside
    Then each gets 20 reports per page from the reports they can see, newest first

  Scenario Outline: An admin approves a report and records its reimbursement
    Given <submitter> submitted a Card expense of 450.00 that is In review
    When a different signed-in admin reviews and approves the report from Accounting
    Then the report is Approved
    And the report records who approved it and when
    When the admin records that the submitter was reimbursed
    Then the report is Reimbursed
    And the report records who logged the reimbursement and when
    And Accounting records a reimbursement outflow of 450.00 for the restaurant
    And the submitter can see the Reimbursed status on their report

    Examples:
      | submitter |
      | a captain |
      | an admin  |

  Scenario Outline: A captain cannot approve or reimburse their own report
    Given a captain's own expense report is <current status>
    When the captain tries to change the report status to <requested status>
    Then the action is refused and the report is still <current status>

    Examples:
      | current status | requested status |
      | In review      | Approved         |
      | Approved       | Reimbursed       |

  Scenario: An admin rejects an expense in review
    Given a captain submitted an expense of 450.00 that is In review
    When the admin rejects the expense from Accounting
    Then the submitter sees the Rejected status and who rejected it
    And the rejected expense cannot be approved or reimbursed
    And the rejected expense contributes no outflow

  Scenario: A captain reads the rejection reason and corrects the same expense
    Given a captain submitted an expense with a description
    When the admin rejects the expense and adds a reason
    Then the captain can read the original description and the rejection reason
    And the captain can correct and resubmit the same expense for review

  Scenario: An admin corrects another account's rejected expense
    Given a captain has a rejected expense available for admin correction
    When an admin corrects and resubmits that rejected expense
    Then the corrected expense keeps its ID and original submitter
    And the corrected expense returns to review without creating a duplicate

  Scenario Outline: Refuse reimbursement before approval or after it has been recorded
    Given an expense report is <current status>
    When an admin tries to record a reimbursement for the report
    Then the action is refused and the report is still <current status>
    And the report has <outflow count> reimbursement outflows in Accounting

    Examples:
      | current status | outflow count |
      | In review      | 0             |
      | Reimbursed     | 1             |

  Scenario: Keep expense reimbursements out of customer payment totals
    Given Accounting shows 1000.00 collected from customer invoices
    And the restaurant has an approved expense report for 450.00
    When an admin records reimbursement of the expense report
    Then the Accounting invoice list shows the expense as Reimbursed with an outflow of 450.00
    And the customer payment total is still 1000.00

  Scenario: Show inflow, expense outflow, and net in Accounting
    Given a "Riverside" invoice was paid with 350.00 Cash, 100.00 Card, and 150.00 UPI
    And a "Hilltop" invoice was paid with 100.00 Cash
    And another "Hilltop" invoice is awaiting payment of 200.00
    And "Riverside" has a reimbursed expense of 40.00
    And "Hilltop" has a reimbursed expense of 30.00
    When an admin opens Accounting
    Then the Inflow block shows
      | component | amount |
      | Cash      | 450.00 |
      | Card      | 100.00 |
      | UPI       | 150.00 |
      | Total     | 700.00 |
    And the Outflow block shows
      | component | amount |
      | Cash      | 0.00   |
      | Card      | 70.00  |
      | UPI       | 0.00   |
      | Total     | 70.00  |
    And one Net block shows 630.00, calculated as total inflow minus total outflow

  Scenario: Count an expense in Accounting outflow once reimbursement is recorded
    Given recorded customer payments total 1000.00
    And the only expense report is for 450.00 paid by Card and is In review
    When an admin opens Accounting
    Then Expenses shows 0.00 and Net shows 1000.00
    When the admin approves the report
    Then Expenses shows 0.00 and Net shows 1000.00
    When the admin records reimbursement
    Then Expenses shows 450.00 and Net shows 550.00
    And total inflow is 1000.00

  Scenario Outline: Show zero inflow and the resulting net when no customer payments exist
    Given there are no recorded customer payments
    And reimbursed expenses total <expenses>
    When an admin opens Accounting
    Then Cash, Card, UPI, and total inflow each show 0.00
    And Expenses shows <expenses> and Net shows <net>

    Examples:
      | expenses | net     |
      | 0.00     | 0.00    |
      | 85.00    | -85.00  |

  Scenario: Apply the same location and date range to Accounting records and totals
    Given Riverside and Hilltop have recorded invoice payments and reimbursements on multiple dates
    When the admin filters Accounting to Riverside and one local day
    Then invoices are matched by checkout time
    And reimbursed expenses are matched by reimbursement time
    And expenses awaiting reimbursement are matched by submission time
    And Inflow, Outflow, and Net reflect the selected location and date range

  Scenario Outline: Select which records to show in Accounting
    Given the location and date filters match invoices and expense reports
    When the admin selects <record type> in the record type filter
    Then Accounting displays <visible records>
    And the cash-flow totals reflect the selected location and date range

    Examples:
      | record type           | visible records              |
      | Invoices and expenses | invoices and expense reports |
      | Invoices              | only invoices                |
      | Expenses              | only expense reports         |

  Scenario: Edit an expense before the review decision
    Given an expense is In review
    When its submitter or an admin saves a correction
    Then the same report remains In review
    And the edit is attributed to the signed-in account with a timestamp
    And the original submission attribution is preserved

  Scenario: Enforce a person name when logging an expense
    Given an account is shared by staff at one location
    When an expense is submitted without a nonblank person name
    Then the submission is refused
    And no expense report is created

  Scenario: Keep a history of administrative expense and receipt changes
    Given an admin can access an expense report
    When that admin edits its values or replaces or removes its receipt
    Then an audit entry records the admin account, time, changed values, and receipt action
    And previous audit entries are retained

  Scenario: Store receipt references and authorize Cloudinary viewing URLs
    Given an expense has an authenticated Cloudinary receipt
    When its submitter or an admin requests the receipt
    Then a time-limited viewing URL is returned without storing image bytes in the database
    And another captain cannot obtain a viewing URL

  Scenario: Retain deletion work until Cloudinary confirms cleanup
    Given an old receipt was removed or replaced
    When Cloudinary deletion fails
    Then the asset reference remains in the deletion queue for a later retry

  Scenario: Preserve existing edit history when enabling receipt actions
    Given the database contains expense edits from before receipt actions were introduced
    When the backend upgrades the schema more than once
    Then expenses remain readable with their previous edit history unchanged
    And new receipt additions and removals are recorded in the same history

  Scenario: Save an expense even when its receipt upload fails
    Given Cloudinary is unavailable
    When an expense is submitted with a receipt photo
    Then the expense is saved with a separate receipt upload error
    And no photo is stored temporarily or queued for upload
    When Cloudinary recovers and the submitter retries the receipt-only upload
    Then the receipt is attached to the same expense
    And its expense values and review status are unchanged

  Scenario: Save expense corrections when a replacement receipt fails
    Given an expense has an existing receipt
    When its values are corrected but a replacement receipt upload fails
    Then the corrected values are saved and the existing receipt is preserved
    And the history records the value changes without a successful receipt action

  # Spend-method entry, approval, reporting, and migration requirements.
  Scenario Outline: Log and display one spend method
    Given a signed-in admin or captain can log expenses for Riverside
    When they submit a valid expense with spend method <method>
    Then the report is In review and records spend method <method>
    And its list entry, details, and correction form show <method>

    Examples:
      | method |
      | Cash   |
      | Card   |
      | UPI    |

  Scenario Outline: Require a supported spend method
    Given all other expense fields are valid
    When a create or value-edit request supplies <method>
    Then the request returns a spend-method validation error
    And no expense values or status are changed

    Examples:
      | method               |
      | no spend method      |
      | an unsupported value |

  Scenario: Correct a spend method before approval
    Given an expense is In review or Rejected with spend method Card
    When its submitter or an admin corrects the method to UPI
    Then the same report is In review with spend method UPI
    And edit history records Card changing to UPI with the editing account and time
    And the original submitter and submission time are preserved

  Scenario: Cash approval immediately records reimbursement
    Given a Cash expense of 40.00 is In review
    When an admin approves it
    Then approval and reimbursement are recorded atomically
    And the report finishes as Reimbursed
    And both actions record that admin and the approval timestamp
    And Cash expense outflow increases by 40.00 on that local day
    And no separate reimbursement action is available

  Scenario Outline: Card and UPI await later reimbursement
    Given a <method> expense of 20.00 is In review
    When an admin approves it
    Then the report is Approved with no reimbursement attribution
    And it contributes no expense outflow
    When an admin later records reimbursement
    Then the report is Reimbursed with the reimbursement admin and timestamp
    And <method> expense outflow increases by 20.00 on the reimbursement day

    Examples:
      | method |
      | Card   |
      | UPI    |

  Scenario: Preserve authorization and prevent duplicate outflow
    Given Cash, Card, and UPI expense reports exist
    Then captains cannot approve or reimburse any of them
    And rejected reports contribute no outflow
    And repeated or concurrent approval or reimbursement cannot count an expense twice
    And successful action attribution is preserved on retries

  Scenario: End the inflow and expense summary with net for each method
    Given the selected location and dates have customer inflow of 450.00 Cash, 100.00 Card, and 150.00 UPI
    And reimbursed expenses are 40.00 Cash, 20.00 Card, and 10.00 UPI
    And other reports are In review, Approved, or Rejected
    When an admin opens Accounting with all payment methods selected
    Then the Cash flow panel shows these method rows and a Total footer
      | Method | Inflow | Expenses | Net    |
      | Cash   | 450.00 | 40.00    | 410.00 |
      | Card   | 100.00 | 20.00    | 80.00  |
      | UPI    | 150.00 | 10.00    | 140.00 |
      | Total  | 700.00 | 70.00    | 630.00 |
    And reports not yet reimbursed contribute no outflow
    And expenses do not alter customer inflow

  Scenario: Show zero values and negative net by method
    Given there are no customer payments
    And the only reimbursed expense is 85.00 UPI
    When an admin opens Accounting
    Then Inflow shows 0.00 for Cash, Card, UPI, and Total
    And Expenses / Outflow shows 0.00 Cash, 0.00 Card, 85.00 UPI, and 85.00 Total
    And Net shows 0.00 Cash, 0.00 Card, -85.00 UPI, and -85.00 Total

  Scenario: Apply location and date filters across all matching records
    Given reports and invoice payments exist at multiple locations and on multiple dates
    And a Cash expense was submitted yesterday and approved today
    When an admin filters Accounting to that expense's location and today
    Then its amount appears under Cash expense outflow today
    And invoices use checkout time and Card or UPI outflow uses reimbursement time
    And every summary board uses all matching records across every page
    And changing the record type changes only the list

  Scenario: Preserve the invoice payment-method filter scope
    Given invoice inflow and reimbursed expenses exist for all three methods
    When an admin selects the Cash invoice payment-method filter
    Then invoice rows and inflow are filtered to Cash
    And expense outflow retains all three spend methods
    And each displayed net equals its displayed inflow minus its displayed outflow

  Scenario: Default older expenses to Cash while preserving history
    Given older expenses have no recorded spend method
    When the spend-method migration runs
    Then every older expense without a method records Cash
    And existing statuses, timestamps, edit history, receipts, and amounts are preserved
    And older Approved reports remain Approved with manual reimbursement available
    And older Reimbursed reports count under Cash on their original reimbursement dates
    And the backfill does not create staff edit entries

  Scenario: Repeat the spend-method migration safely
    Given the spend-method migration has run before
    And some expenses now record Card or UPI
    When the migration runs again
    Then recorded Cash, Card, and UPI methods are preserved
    And no report is automatically reimbursed by migration
