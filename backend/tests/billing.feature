@billing
Feature: Table billing, customers and accounting

  Background:
    Given a restaurant with 4 tables serving "Tea" at {"standard":"40.50"} and "Tikka" at {"Half":"180.00","Full":"320.00"}
    And the captain "ravi" works there

  Scenario: Open a bill and add to it
    When "ravi" orders 2 "Tea" "standard" for table 1
    And "ravi" orders 1 "Tea" "standard" for table 1
    And "ravi" orders 1 "Tikka" "Half" for table 1
    Then the bill has 3 "Tea" and 1 "Tikka" and totals "301.50"
    And the occupied tables are [1]

  Scenario Outline: Refuse an order that can't be served
    When "ravi" orders <quantity> "<item>" "<portion>" for table <table>
    Then the request fails with status <status>
    And the occupied tables are []

    Examples:
      | quantity | item   | portion  | table | status |
      | 1        | Tea    | Half     | 1     | 422    |
      | 1        | Secret | standard | 1     | 422    |
      | 0        | Tea    | standard | 1     | 422    |
      | 1        | Tea    | standard | 5     | 404    |
      | 1        | Tea    | standard | 0     | 404    |

  Scenario: Later menu prices don't change an open bill
    Given "ravi" orders 1 "Tea" "standard" for table 1
    When the admin changes the price of "Tea" to {"standard":"50.00"}
    And "ravi" orders 1 "Tea" "standard" for table 1
    Then the bill lines are [["40.50",1],["50.00",1]] and total "90.50"

  Scenario: Removing items records the reason
    Given "ravi" orders 3 "Tea" "standard" for table 1
    When "ravi" lowers the first item to 1 because "Guest changed their mind"
    Then the bill lines are [["40.50",1]] and total "40.50"
    And the history is [[0,3,"First order"],[3,1,"Guest changed their mind"]]

  Scenario: Removing items needs a reason
    Given "ravi" orders 3 "Tea" "standard" for table 1
    When "ravi" lowers the first item to 1 because "  "
    Then the request fails with status 422

  Scenario: Removing the last item frees the table
    Given "ravi" orders 1 "Tea" "standard" for table 1
    When "ravi" lowers the first item to 0 because "Entered by mistake"
    Then the occupied tables are []
    And the accounting total is "0.00"

  Scenario Outline: Collect payment
    Given "ravi" orders 2 "Tea" "standard" for table 1
    When "ravi" collects "81.00" by <method> from "Meera" on "<phone>"
    Then the bill is paid by <method> with customer "Meera" on "<saved>"
    And the occupied tables are []
    And the accounting total is "81.00"

    Examples:
      | method | phone            | saved         |
      | cash   | 98765 43210      | +919876543210 |
      | upi    | +91-9876543210   | +919876543210 |
      | upi    | +44 7911 123456  | +447911123456 |

  Scenario Outline: Refuse a payment
    Given "ravi" orders 2 "Tea" "standard" for table 1
    When "ravi" collects "<amount>" by <method> from "<name>" on "<phone>"
    Then the request fails with status <status>
    And the occupied tables are [1]
    And no customer is saved
    And the accounting total is "0.00"

    Examples:
      | amount | method | name  | phone      | status |
      | 80.00  | cash   | Meera | 9876543210 | 409    |
      | 81.00  | card   | Meera | 9876543210 | 422    |
      | 81.00  | cash   | -     | 12345      | 422    |

  Scenario: A bill is paid once
    Given "ravi" orders 2 "Tea" "standard" for table 1
    When "ravi" collects "81.00" by cash from "Meera" on "9876543210"
    And "ravi" collects "81.00" by cash from "Meera" on "9876543210"
    Then the request fails with status 409
    And the accounting total is "81.00"

  Scenario: A returning customer is saved once
    Given "ravi" orders 2 "Tea" "standard" for table 1
    And "ravi" collects "81.00" by cash from "Meera" on "9876543210"
    And "ravi" orders 2 "Tea" "standard" for table 2
    When "ravi" collects "81.00" by upi from "Meera K" on "09876543210"
    Then the saved customers are [["Meera K","+919876543210"]]
    And the accounting total is "162.00"
