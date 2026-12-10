@access
Feature: Sign-in, roles and restaurant allocation

  Scenario: Sign in with a username in any case
    When "ASHA" signs in with the right password
    Then the sign-in returns a token for "asha"

  Scenario Outline: Refuse a wrong sign-in
    When "<username>" signs in with the password "<password>"
    Then the sign-in is refused

    Examples:
      | username | password      |
      | asha     | wrong-horse   |
      | nobody   | correct-horse |

  Scenario Outline: Refuse a request without a valid token
    When I list restaurants with <token>
    Then the API asks me to sign in

    Examples:
      | token                             |
      | no token                          |
      | a malformed token                 |
      | an expired token                  |
      | a token signed with another key   |
      | an unsigned token                 |

  Scenario: A captain only sees allocated restaurants
    Given the restaurants "Riverside, Hilltop"
    And the captain "ravi" is allocated "Riverside"
    Then "ravi" sees the restaurants "Riverside"
    And "ravi" cannot open "Hilltop"

  Scenario: A captain only opens menus their restaurants serve
    Given the restaurants "Riverside, Hilltop"
    And the captain "ravi" is allocated "Riverside"
    And the menu "Lunch" is served at "Riverside"
    And the menu "Dinner" is served at "Hilltop"
    Then "ravi" can open the menu "Lunch"
    And "ravi" cannot open the menu "Dinner"

  Scenario: Replace a captain's restaurant allocation
    Given the restaurants "Riverside, Hilltop"
    And the captain "ravi" is allocated "Riverside"
    And "ravi" is signed in
    When the admin replaces "ravi"'s allocation with "Hilltop"
    Then "ravi" sees the restaurants "Hilltop"
    And "ravi" cannot open "Riverside"

  Scenario: Add a restaurant to a captain's existing allocation
    Given the restaurants "Riverside, Hilltop"
    And the captain "ravi" is allocated "Riverside"
    And "ravi" is signed in
    When the admin adds "Hilltop" to "ravi"'s allocation
    Then "ravi" sees the restaurants "Riverside, Hilltop"

  Scenario Outline: Revoke a captain's token
    Given the restaurants "Riverside"
    And the captain "ravi" is allocated "Riverside"
    And "ravi" is signed in
    When the admin changes "ravi" with <changes>
    Then the token of "ravi" no longer works

    Examples:
      | changes                        |
      | {"is_active": false}           |
      | {"password": "a-new-password"} |

  Scenario Outline: An admin keeps their own access
    When the admin changes "asha" with <changes>
    Then the change is refused with status 409

    Examples:
      | changes              |
      | {"is_active": false} |
      | {"role": "captain"}  |

  Scenario Outline: Reject an invalid user
    When the admin creates a user with <details>
    Then the change is refused with status <status>

    Examples:
      | details                   | status |
      | {"username": "Asha"}      | 409    |
      | {"username": "a b"}       | 422    |
      | {"password": "short"}     | 422    |
      | {"role": "owner"}         | 422    |
      | {"restaurant_ids": [999]} | 422    |
