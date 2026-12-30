Feature: Attendance hours and overtime reports

  Scenario Outline: Export a period report as an authenticated PDF attachment
    Given a roster member assigned 600 normal minutes
    And the member completed work from "08:00:00" to "19:30:00" on "2026-12-22"
    When I download the "<period>" PDF report for "2026-12-22"
    Then a PDF attachment includes the member, worked hours, and overtime

    Examples:
      | period |
      | day    |
      | week   |
      | month  |

  Scenario Outline: Calculate OT for a completed day
    Given a roster member assigned <normal> normal minutes
    And the member completed work from "08:00:00" to "<checkout>" on "2026-12-22"
    When I request the day report for "2026-12-22"
    Then the report shows 1 worked day, <worked> worked seconds, and <ot> overtime seconds

    Examples:
      | normal | checkout | worked | ot   |
      | 600    | 18:45:00 | 38700  | 0    |
      | 600    | 19:00:00 | 39600  | 0    |
      | 600    | 19:00:01 | 39601  | 3601 |
      | 600    | 19:30:00 | 41400  | 5400 |
      | 660    | 20:00:00 | 43200  | 0    |
      | 660    | 20:30:00 | 45000  | 5400 |

  Scenario: Preserve historical assignments when normal hours change
    Given a roster member assigned 600 normal minutes
    And the member completed work from "08:00:00" to "19:30:00" on "2026-12-22"
    When normal work is scheduled as 660 minutes from "2026-12-24"
    And I request the day report for "2026-12-22"
    Then the report shows 1 worked day, 41400 worked seconds, and 5400 overtime seconds
    And the daily assignment is 600 minutes
