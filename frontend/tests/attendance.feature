@frontend @attendance
Feature: Manage and record branch attendance in the web app

  Rule: All restaurants shows staff together without losing branch identity

    Scenario Outline: View all accessible restaurants in attendance
      Given I am signed in with access to "Riverside" and "Hilltop"
      When I open "<view>" and choose "All restaurants"
      Then staff from both branches are visible with restaurant names and locations
      And staff from restaurants I cannot access are absent
      When I reload the page
      Then "All restaurants" remains selected

      Examples:
        | view      |
        | Daily log |
        | Report    |

    Scenario: Record a punch for a staff member from the combined daily log
      Given I am viewing today's attendance for "All restaurants"
      And "Sita" belongs to "Hilltop"
      When I expand "Sita" and choose "Check in"
      Then the punch is saved under "Hilltop" for Sita's roster ID
      And archived-branch history stays readable without new-punch actions

    Scenario: Filter and export a combined report
      Given I am viewing "All restaurants" in the attendance report
      When I choose a person from "Hilltop" and a month
      Then the report includes only that roster member's work for the selected month
      When I download the PDF
      Then its heading and filename identify the all-restaurants scope
      And its summaries and daily breakdowns identify the employee's branch

    Scenario: Switch scope without carrying a person from another branch
      Given I selected a person in an all-restaurants week report
      When I select "Riverside" in the restaurant filter
      Then the person filter resets to "All staff"
      And the selected week and reference date remain unchanged

    Scenario: View all roster members in Staff
      Given I am an admin in "Staff → Attendance roster"
      When I choose "All restaurants"
      Then every roster member is shown with their restaurant label
      And adding a member requires selecting a single restaurant
      And editing an existing member retains that member's restaurant

  Rule: Attendance reports are discoverable and filterable

    Scenario Outline: Download a filtered report directly as a PDF
      Given I am viewing a loaded "<period>" attendance report for "<person>" at "Riverside"
      When I choose "Download PDF"
      Then a PDF file downloads using the same branch, reference date, period, and person filter
      And it includes days worked, hours worked, OT, incomplete days, and all daily breakdowns
      And the current page filters are unchanged

      Examples:
        | period | person    |
        | Date   | All staff |
        | Week   | Sita      |
        | Month  | All staff |

    Scenario: Show download progress and allow a retry after failure
      Given I have loaded an attendance report
      When I download it as a PDF
      Then the download action shows progress and prevents duplicate requests
      When the download fails
      Then the report stays visible with a download error
      And I can retry the PDF download

    Scenario: Download a valid empty attendance report
      Given I have loaded a report with no staff in the selected period
      When I choose "Download PDF"
      Then a PDF downloads with zero totals and a no-data message

    Scenario: Prevent downloading a report that is still loading or failed
      Given the selected attendance report is loading or unavailable
      Then "Download PDF" is disabled

    Scenario: Open the report from Attendance
      Given I am viewing Attendance for "Riverside"
      When I choose "Report" beside "Daily log"
      Then I see "All staff" and "Date" selected for today in the restaurant's time zone
      And the report shows days worked, hours worked, OT, and incomplete days for each person

    Scenario Outline: Filter a person by a date, week, or month
      Given I am viewing the attendance report for "Riverside"
      When I choose "Sita" and "<period>" with reference date 2026-12-23
      Then the report shows only "Sita" from <start> through <end>
      And I can expand her daily breakdown to see assigned hours, worked hours, and OT
      When I reload the page
      Then the restaurant, person, period, and reference date remain selected

      Examples:
        | period | start      | end        |
        | Date   | 2026-12-23 | 2026-12-23 |
        | Week   | 2026-12-21 | 2026-12-27 |
        | Month  | 2026-12-01 | 2026-12-31 |

    Scenario: Keep incomplete punches visible without inventing hours
      Given a staff member has only a check-in in the selected report period
      When I open the attendance report
      Then that person has zero completed hours and an incomplete-day warning
      And a person with no punches has zero days, worked hours, and OT

    Scenario: Show reports within a phone screen
      Given I open the attendance report in a 320px wide viewport
      When I choose all staff for a month
      Then filters and person summaries fit the screen
      And the daily breakdown can be read without making the page scroll sideways

  Rule: Admins assign normal hours and schedule later changes

    Scenario: Set a ten-hour assignment while adding staff
      Given I am adding a roster member as an admin
      Then "Normal working hours" defaults to 11
      When I change it to 10 and save the staff member
      Then their roster entry shows 10 normal hours per day

    Scenario: Schedule eleven hours without rewriting ten-hour attendance
      Given I am editing a staff member who has a 10-hour assignment
      When I change normal working hours to 11
      Then "Effective from" defaults to tomorrow in the restaurant's time zone
      And I see the existing assignment history
      When I save the change for tomorrow
      Then the roster shows the scheduled 11-hour assignment
      And earlier attendance reports keep the 10-hour assignment and original OT

    Scenario: Leave an assignment unchanged when editing a name
      Given I am editing a roster member's name
      When I save a new name without changing their hours
      Then the employee identity and working-hour assignments remain unchanged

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
