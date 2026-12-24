@frontend @attendance
Feature: Manage and record branch attendance in the web app

  Rule: Captains use the daily attendance log for their assigned restaurants

    Scenario: Open attendance for an assigned restaurant
      Given I am signed in as a captain assigned only to "Riverside"
      When I choose "View attendance" for "Riverside" from "My restaurants"
      Then I see the "Riverside" roster for today's date in the restaurant's time zone
      And the restaurant selector only offers "Riverside"

    Scenario: Mark a second visit in the same day
      Given I am signed in as a captain viewing today's attendance for "Riverside"
      And "Sita" already has one check-in and checkout pair today
      When I expand "Sita" and choose "Check in"
      Then her row shows the new check-in and "Checked in"
      When I choose "Check out" in her expanded row
      Then her row shows both pairs in attendance time order

  Rule: Admins can collapse staff sections and manage one restaurant's roster at a time

    Scenario: Collapse and reopen each staff section with one click
      Given I am signed in as an admin on "Staff"
      And "User logins" and "Attendance roster" are expanded
      When I click the "User logins" heading once
      Then the user list and "Add user" action are hidden
      And "Attendance roster" remains expanded
      When I click the "User logins" heading again
      Then the user list and "Add user" action are visible
      When I click the "Attendance roster" heading once
      Then its restaurant selector and roster are hidden
      And "User logins" remains expanded
      When I click the "Attendance roster" heading again
      Then its restaurant selector and roster are visible

    Scenario: Switch rosters and add a member to the selected restaurant
      Given I am signed in as an admin on "Staff"
      And "Sita" is on the "Riverside" roster and "Ravi" is on the "Hilltop" roster
      When I select "Riverside" under "Attendance roster"
      Then the roster shows "Sita" and excludes "Ravi"
      When I switch to "Hilltop"
      Then the roster shows "Ravi" and excludes "Sita"
      When I use "Add roster member" to add "Meera"
      Then "Meera" appears on the "Hilltop" roster only

    Scenario Outline: Keep restaurant controls within a narrow phone screen
      Given I am signed in as an admin using a <width> wide viewport
      And the selected restaurant has a long name and location
      When I open "Attendance roster" in "Staff"
      Then the restaurant selector fits inside the section and "Add roster member" is visible below it
      When I open "Attendance" for the same restaurant
      Then the restaurant, date, and search controls fit without making the page scroll sideways

      Examples:
        | width |
        | 320px |
        | 390px |

  Rule: The daily log starts as a compact list with punch history collapsed

    Scenario: See each person's status and latest punch at a glance
      Given I am viewing today's attendance for "Riverside"
      And "Meera" has no punches, "Ravi" last checked in at 09:15, and "Sita" last checked out at 12:30
      When the daily log opens
      Then the collapsed rows show "Meera" with "No punches", "Ravi" with "Checked in" at 09:15, and "Sita" with "Checked out" at 12:30
      And full punch history and row actions are hidden until a row is expanded

    Scenario: Find an employee by name in a long roster
      Given I am viewing the daily log for "Riverside" with "Sita" near the end of the roster
      When I type "sita" in "Search by name"
      Then the list shows only roster members whose names match the search
      When I clear the search
      Then I see the full roster for the same branch and date

    Scenario: Expand one employee to see the next action and their punch history
      Given I am signed in as a captain viewing today's attendance for "Riverside"
      And "Ravi" has checked in and "Sita" has checked out
      When I expand "Ravi"
      Then I see his punches in time order and the "Check out" and "Add missed punch" actions
      When I expand "Sita"
      Then "Ravi" collapses and "Sita" shows her punches and the "Check in" action

    Scenario: See an outstanding checkout in a past day's summary
      Given I am viewing yesterday's attendance for "Riverside"
      And "Sita" checked in at 09:15 without a checkout
      Then her collapsed row shows "Checkout missing" with her 09:15 check-in
      When I expand her row as an assigned captain
      Then I can add a missed punch for that date

    Scenario: Read and expand a row on a narrow phone screen
      Given I am viewing yesterday's attendance in a 320px wide viewport
      And an employee with a long name checked in at 09:15 without a checkout
      Then their name, "Checkout missing" status, and latest time are visible within the row
      When I expand the row
      Then the punch history and available actions fit without making the page scroll sideways

  Rule: Attendance date and punch time have visible picker controls

    Scenario: Open the attendance calendar and load an earlier day
      Given I am viewing today's attendance for "Riverside"
      When I click the "Attendance date" control with the calendar icon
      Then a calendar opens with the current selection highlighted
      When I select yesterday in the calendar
      Then the calendar closes and the daily log shows yesterday's roster and punches
      When I choose "Today"
      Then the log returns to today's date in the restaurant's time zone

    Scenario: Use the clock face to add a missed punch
      Given I am signed in as a captain viewing yesterday's attendance for "Riverside"
      And "Sita" has no punches on that date
      When I expand "Sita" and choose "Add missed punch"
      And choose "Check in" as the punch type
      And open the clock icon next to "Attendance time"
      Then I see a clock face with an AM or PM choice
      When I select 9 AM and minute 17 on the face and choose "Set time"
      Then the "Attendance time" field shows 9:17 and the "AM/PM" dropdown shows "AM"
      When I choose "Add punch"
      Then the log shows the 09:17 check-in on the selected date
      And the punch shows the separate entry time and recording account

    Scenario Outline: Type a 12-hour time with or without a colon
      Given I am signed in as a captain adding a missed check-in for "Sita" on yesterday's date
      When I type "<typed time>" into "Attendance time"
      Then "Add punch" is disabled until I choose AM or PM
      When I choose "<period>" from the "AM/PM" dropdown
      Then the "Attendance time" field shows "<formatted time>"
      When I choose "Add punch"
      Then the log shows a check-in at <saved time> on the selected date

      Examples:
        | typed time | period | formatted time | saved time |
        | 915        | PM     | 9:15           | 21:15      |
        | 9:15       | PM     | 9:15           | 21:15      |
        | 1200       | AM     | 12:00          | 00:00      |
        | 1200       | PM     | 12:00          | 12:00      |

    Scenario: Reject a time outside the 12-hour clock
      Given I am signed in as a captain adding a missed check-in for "Sita"
      When I type 13:00 into "Attendance time" and select "PM"
      Then "Add punch" is disabled

    Scenario: Use typed time or the clock face to correct a punch
      Given I am signed in as an admin viewing a 21:15 check-in from yesterday
      When I expand the employee's row and choose to correct the punch time
      Then the "Attendance time" field shows 9:15 and the "AM/PM" dropdown shows "PM"
      When I enter 930 and save the correction with a reason
      Then the daily log shows the 21:30 check-in
      And opening "Correction history" shows both times and the reason
