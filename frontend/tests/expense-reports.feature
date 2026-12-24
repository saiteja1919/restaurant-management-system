@frontend @expenses
Feature: Log expense spend methods, correct reports, and manage receipt photos

  Scenario: Require a person name on a shared device
    Given I am signed in using the shared account for my restaurant location
    When I log an expense incurred by "Sita"
    Then the form requires a nonblank person name
    And the expense records "Sita" separately from the submitting account
    And a missing or blank person name prevents submission

  Scenario: Correct a rejected expense without creating another record
    Given my expense was rejected with a reason
    When I choose "Edit and resubmit"
    Then the form is filled with the existing expense values
    And I can read the rejection reason
    When I correct the expense and resubmit it
    Then the same expense ID returns to "In review"
    And no duplicate expense is created
    And the admin can review the corrected expense again

  Scenario Outline: An admin edits a rejected expense from the expense reports page
    Given I am signed in as an admin
    And a rejected expense was submitted by <submitter>
    When I open "Expense reports" and expand that rejected expense
    Then "Edit and resubmit" is visible
    When I choose "Edit and resubmit"
    Then the form is filled with the existing expense values
    And I can read the rejection reason
    When I correct the expense and resubmit it
    Then the same expense ID returns to "In review"
    And the original submitting account remains recorded
    And no duplicate expense is created

    Examples:
      | submitter       |
      | my account      |
      | another admin   |
      | a captain       |

  Scenario Outline: Prevent changes to approved or reimbursed expenses
    Given my expense status is <status>
    When I view its available actions
    Then "Edit and resubmit" is not available

    Examples:
      | status     |
      | Approved   |
      | Reimbursed |

  Scenario: Prevent a captain editing another account's rejected expense
    Given I am signed in as a captain
    And another account submitted a rejected expense
    When I try to resubmit that expense
    Then access is refused
    And the expense is unchanged

  Scenario: Submit an expense with an optional receipt photo
    Given I am logging an expense
    When I select a JPG, PNG, or WebP photo no larger than 10 MB
    Then I see a receipt preview
    And the photo is converted to JPEG of at most 250000 bytes
    When I submit the expense
    Then the receipt is stored as an authenticated Cloudinary asset
    And the database stores its asset reference without image bytes
    And the expense list loads without downloading the receipt photo

  Scenario: Submit an expense without a receipt
    Given all required expense fields are valid
    When I submit without selecting a receipt photo
    Then the expense is submitted for review

  Scenario: Save the expense and retry only the failed receipt upload
    Given I am logging an expense with a receipt photo
    When Cloudinary fails to upload the receipt
    Then the expense is saved and a save confirmation is displayed
    And an actionable upload error appears only in the receipt section
    And the form retains my selected photo for a manual retry
    And no photo is stored temporarily or queued for upload
    When I retry the receipt upload after Cloudinary recovers
    Then the receipt is attached to the same expense without creating a duplicate

  Scenario: Attach a receipt later after closing the form
    Given my expense was saved but its receipt upload failed
    When I choose Done or close the form
    Then the saved expense remains in the list
    When I expand that expense and choose Attach receipt photo
    And select a photo and upload it successfully
    Then the receipt is attached without changing the expense values or review status

  Scenario: Preserve the receipt when correcting an expense
    Given my rejected expense has a receipt photo
    When I correct and resubmit it without selecting another photo
    Then the existing receipt remains attached to the same expense

  Scenario: Restrict receipt access to the submitter and admins
    Given an expense has a private receipt photo
    When the submitting account or an admin chooses "View receipt"
    Then a permission check provides a time-limited Cloudinary viewing URL
    And the receipt photo is displayed
    But another account cannot view or remove that receipt

  Scenario: Keep photos until manually removed
    Given my expense has a receipt photo
    When time passes without a removal request
    Then the receipt stays attached without automatic expiry
    When I choose "Remove receipt photo"
    Then the receipt photo is removed
    And the expense ID, amount, and review status are preserved

  Scenario: Refuse an unsupported or oversized photo
    Given I am logging an expense
    When I select an unsupported image format or a file larger than 10 MB
    Then I see an actionable photo error
    And the photo is not attached

  Scenario Outline: Correct an expense while it is being reviewed
    Given I am signed in as <role>
    And I can access an expense that is In review
    When I expand the expense
    Then "Edit expense" is visible
    When I save corrections
    Then the same expense remains In review
    And its original submitter and submission time are preserved
    And the edit history records the editing account, time, and changed fields

    Examples:
      | role                    |
      | an admin                |
      | the submitting captain  |

  Scenario: Audit replacement and removal of receipt photos
    Given an expense has a receipt photo
    When an admin replaces or removes the receipt
    Then the history records that admin's account and the action time
    And it identifies whether the receipt was added, replaced, or removed
    And earlier expense edits remain visible
    And the original submitter remains recorded

  Scenario: A captain sees only expenses submitted through their account
    Given two captains use different logged-in accounts at the same location
    When one captain opens My expenses
    Then only expenses submitted through that captain's account are visible
    And expenses from people using the same shared account appear together

  Scenario: Retry Cloudinary deletion when the service is unavailable
    Given a receipt is removed or replaced
    When Cloudinary cannot delete the old asset immediately
    Then the old asset is queued for deletion
    And a later cleanup run retries deletion with CDN invalidation
    And the expense audit history is preserved

  Scenario: Keep an existing receipt when a Cloudinary upload fails
    Given an expense has a receipt
    When replacing its receipt fails at Cloudinary
    Then the expense corrections are saved and the existing receipt remains unchanged
    And an actionable upload error appears only in the receipt section
    And I can retry replacing only the receipt later

  Scenario: Show restaurant names when an expense changes location
    Given an expense edit changed its restaurant from Central to Riverside
    When I expand its edit history
    Then the change shows "Restaurant: Central → Riverside"
    And numeric restaurant IDs are not displayed as names
    And a restaurant missing from the available catalog is shown as "Unavailable restaurant"

  Scenario Outline: Require and display the expense spend method
    Given I am logging an expense
    When I choose <method> as the spend method and submit valid expense details
    Then the expense list and expanded details show <method>
    And the correction form retains <method>
    And submitting without a spend method is prevented

    Examples:
      | method |
      | Cash   |
      | Card   |
      | UPI    |

  Scenario: Explain immediate reimbursement before approving Cash
    Given I am an admin reviewing a Cash expense
    When I choose Approve
    Then the confirmation explains that approval immediately marks it Reimbursed
    When I confirm approval
    Then the report shows Reimbursed without a separate reimbursement action
    And the Cash expense outflow and Cash net update

  Scenario Outline: Keep Card and UPI approved until reimbursement
    Given I am an admin reviewing a <method> expense
    When I approve it
    Then it shows Approved with a Mark reimbursed action
    And it contributes no expense outflow until reimbursement is recorded

    Examples:
      | method |
      | Card   |
      | UPI    |

  Scenario: Display cash flow in one panel
    Given customer inflow and reimbursed expenses exist for Cash, Card, and UPI
    When I open Accounting
    Then one Cash flow panel shows overall net in the header
    And a table shows Cash, Card, and UPI rows with Inflow, Expenses, and Net columns
    And a separated Total footer summarizes all three methods
    And the Net column is emphasized and negative nets are red
    And mobile rows show three labeled amounts beneath each method
    And a note explains that expenses include reimbursed reports
    And zero values and negative nets are displayed
