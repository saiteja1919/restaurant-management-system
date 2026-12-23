@frontend @expenses
Feature: Edit and resubmit expense reports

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

  Scenario: A captain sees only expenses submitted through their account
    Given two captains use different logged-in accounts at the same location
    When one captain opens My expenses
    Then only expenses submitted through that captain's account are visible
    And expenses from people using the same shared account appear together

  Scenario: Show restaurant names when an expense changes location
    Given an expense edit changed its restaurant from Central to Riverside
    When I expand its edit history
    Then the change shows "Restaurant: Central → Riverside"
    And numeric restaurant IDs are not displayed as names
    And a restaurant missing from the available catalog is shown as "Unavailable restaurant"
