@restaurant_setup
Feature: Restaurant setup

  Scenario Outline: Register a restaurant and retrieve its details
    When I register a restaurant with <table_count> tables
    Then I can retrieve the restaurant by ID with the submitted details

    Examples:
      | table_count |
      | 12          |
      | 0           |

  Scenario: Trim outer whitespace from saved restaurant details
    When I register a restaurant named "  River  Side  " in "  New Town  "
    Then the saved restaurant is named "River  Side" in "New Town"

  Scenario Outline: Reject a missing restaurant name or location
    When I register a restaurant without a <field>
    Then the <field> is rejected

    Examples:
      | field    |
      | name     |
      | location |

  Scenario Outline: Reject a blank or non-string restaurant name or location
    When I register a restaurant with <value> as its <field>
    Then the <field> is rejected

    Examples:
      | field    | value |
      | name     | ""    |
      | name     | "   " |
      | name     | 123   |
      | location | ""    |
      | location | "   " |
      | location | 123   |

  Scenario: List a registered restaurant
    Given I have registered a restaurant
    When I list restaurants
    Then the registered restaurant appears in the list

  @restaurant_setup
  Scenario: Admin replaces a restaurant's name, location, and table count
    Given a restaurant exists with name "Riverside", location "Central", and 12 tables
    When the admin updates it to name "Riverside Cafe", location "North End", and 8 tables
    Then the update response and restaurant lookup contain the new details

  @restaurant_setup
  Scenario: Reject editing an unknown restaurant
    When I update restaurant ID 999 to "Riverside Cafe" in "North End" with 8 tables
    Then the restaurant update is rejected because it was not found

  Scenario: Reject a negative table count
    When I register a restaurant with -1 tables
    Then the table count is rejected

  Scenario: Reject a table count beyond the supported range
    When I register a restaurant with 9223372036854775808 tables
    Then the table count is rejected

  Scenario Outline: Look up an unknown restaurant
    When I look up restaurant ID <restaurant_id>
    Then the API reports that the restaurant was not found

    Examples:
      | restaurant_id        |
      | 1                    |
      | 9223372036854775808  |
      | -9223372036854775809 |
