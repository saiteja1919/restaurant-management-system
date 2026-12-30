Feature: Attendance across accessible restaurants

  Scenario: Admin reports combine staff at different restaurants
    Given attendance is recorded at two restaurants
    When the admin reads the all-restaurants month report
    Then the report contains both restaurants and the combined worked time and OT

  Scenario: Captains only receive their allocated restaurants in combined attendance
    Given attendance is recorded at two restaurants
    When the captain reads all-restaurants attendance and reports
    Then only allocated restaurant staff and their work are returned

  Scenario: Download an all-restaurants PDF
    Given attendance is recorded at two restaurants
    When the admin downloads the all-restaurants PDF
    Then the PDF contains both branch labels and the combined attendance totals
