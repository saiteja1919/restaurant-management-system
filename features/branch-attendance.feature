@attendance
Feature: Record daily attendance by restaurant branch
  Admins manage the attendance roster. Captains record punches at their assigned
  restaurants. Admins can review and correct punches at any restaurant.

  Rule: All restaurants combines only accessible branches

    Scenario: Review every restaurant's staff together
      Given I am an admin viewing attendance
      When I choose "All restaurants"
      Then the daily log shows accessible restaurants' staff with branch names and locations
      And I can change the date or search by name
      And a punch still records against the selected employee's own restaurant

    Scenario: A captain's combined attendance remains limited to allocations
      Given "Priya" is allocated to "Riverside" and "Hilltop" but not "Central"
      When she chooses "All restaurants" in attendance
      Then staff from "Riverside" and "Hilltop" are visible
      And no "Central" staff or attendance is returned

    Scenario: Report and download attendance across restaurants
      Given I am viewing a month report for "All restaurants"
      Then person options and staff summaries include restaurant labels
      And totals combine only accessible staff in the selected period
      When I choose "Download PDF"
      Then the PDF identifies "All restaurants" and each employee's restaurant
      When I choose one restaurant
      Then the person filter clears while the month and reference date remain selected

  Rule: The roster determines whose attendance can be recorded

    Scenario: An admin adds a staff member who has no app login
      Given I am signed in as an admin
      And "Riverside" is an active restaurant
      When I open "Staff" and add "Sita" to the attendance roster for "Riverside"
      Then "Sita" appears on the "Riverside" roster for today
      And no login is required to record attendance for "Sita"

    Scenario: A name change preserves attendance history
      Given "Sita" has punches recorded at "Riverside" on 2026-12-22
      And I am signed in as an admin
      When I update her roster name to "Sita Rao"
      Then her existing punches are still linked to the same employee

    Scenario: A former staff member remains visible on dates they were on the roster
      Given "Sita" was on the "Riverside" roster on 2026-12-22
      And "Sita" has punches on 2026-12-22
      When an admin ends her roster membership after 2026-12-22
      Then "Sita" and her punches are still visible on 2026-12-22
      And "Sita" is not listed on the daily roster for 2026-12-23

  Rule: Access follows existing restaurant allocations

    Scenario: Reporting follows the same branch access as punching
      Given "Priya" is a captain assigned only to "Riverside"
      When she opens the attendance report
      Then she can report on all staff or a selected person at "Riverside"
      And she cannot report on "Hilltop" or select a "Hilltop" employee under "Riverside"

    Scenario: A captain can mark their own attendance from the roster
      Given "Priya" is signed in as a captain assigned to "Riverside"
      And an admin has added "Priya" to the "Riverside" roster
      When she checks in beside her name in the daily attendance log
      Then the check-in is recorded for her roster entry
      And her captain account is recorded as the account that made the punch

    Scenario: A captain cannot access another branch's attendance
      Given "Priya" is signed in as a captain assigned only to "Riverside"
      When she opens "Attendance"
      Then she can select "Riverside" and cannot select "Hilltop"
      And opening the "Hilltop" log directly or submitting a punch there is refused
      And submitting a punch under "Riverside" for an employee rostered only at "Hilltop" is refused

    Scenario: A captain cannot manage the roster
      Given "Priya" is signed in as a captain assigned to "Riverside"
      When she attempts to add, edit, or deactivate an employee on that branch's roster
      Then the change is refused

    Scenario: An admin can review any branch's attendance
      Given I am signed in as an admin
      And punches are recorded at "Riverside" and "Hilltop" on 2026-12-22
      When I open the daily log for 2026-12-22 and select either restaurant
      Then I see that restaurant's roster and punches for the selected date

  Rule: The daily log shows the branch's local attendance date and actual punches

    Background:
      Given "Priya" is signed in as a captain assigned to "Riverside"
      And "Sita" is on the "Riverside" roster on 2026-12-22 and 2026-12-23

    Scenario: The log defaults to today at the branch
      Given it is 08:00 on 2026-12-23 in the branch's local time
      When "Priya" opens attendance for "Riverside"
      Then the selected date is 2026-12-23 regardless of the device's time zone

    Scenario: Record a live check-in and checkout
      Given it is 09:00 on 2026-12-23 in the branch's local time
      When "Priya" taps "Check in" for "Sita"
      Then the check-in time and entry time are both recorded as 09:00 on 2026-12-23
      And "Priya" is recorded as the account that made the punch
      When "Priya" taps "Check out" for "Sita" at 17:00 on the same date
      Then the log shows the 09:00 check-in followed by the 17:00 checkout

    Scenario Outline: Record a missed punch for a previous day
      Given it is 08:00 on 2026-12-23 in the branch's local time
      And "Sita" has <existing punches> on 2026-12-22
      When "Priya" opens the log for 2026-12-22
      And adds a missed <punch> for "Sita" at <attendance time>
      Then the <punch> appears on 2026-12-22 at <attendance time>
      And its details show it was entered by "Priya" on 2026-12-23 at 08:00

      Examples:
        | existing punches         | punch    | attendance time |
        | no punches               | check-in | 09:00           |
        | only a check-in at 09:00 | checkout | 17:00           |

    Scenario: See a day with no punches or an outstanding checkout
      Given it is 08:00 on 2026-12-24 in the branch's local time
      And "Sita" has no punches on 2026-12-22
      And "Sita" has only a 09:00 check-in on 2026-12-23
      When "Priya" opens the log for 2026-12-22
      Then "Sita" is listed with "No punches"
      When "Priya" switches to the log for 2026-12-23
      Then "Sita" is listed with the 09:00 check-in and "Checkout missing"

    Scenario: Record a second visit on the same day
      Given "Sita" checked in at 09:00 and checked out at 12:00 on 2026-12-23
      When "Priya" records a check-in at 14:00 and a checkout at 18:00 on the same date
      Then all four punches appear in attendance time order on 2026-12-23

    Scenario Outline: Refuse invalid punches
      Given it is 10:00 on 2026-12-23 in the branch's local time
      And "Sita" has a 09:00 check-in as her only punch on 2026-12-23
      When "Priya" attempts to add <punch> on that date
      Then the change is refused and the original check-in remains

      Examples:
        | punch                      |
        | another 09:00 check-in      |
        | a 09:30 check-in            |
        | an 08:30 checkout           |
        | a future checkout at 11:00 |

  Rule: Admin corrections preserve what was originally entered

    Scenario: An admin corrects an existing punch with a reason
      Given "Priya" recorded a 17:00 checkout for "Sita" at "Riverside"
      And I am signed in as an admin
      When I correct the attendance time to 17:30 and enter a reason
      Then the daily log shows the corrected checkout at 17:30
      And the punch retains its original entry time and account
      And the correction history shows both attendance times, the reason, and who made the correction and when

    Scenario: A captain cannot overwrite an existing punch
      Given "Priya" is signed in as a captain assigned to "Riverside"
      And the branch has an existing checkout
      When she attempts to change that saved checkout time
      Then the change is refused

  Rule: Assigned hours are effective-dated and historical work is preserved

    Scenario: Add an employee with normal working hours
      Given I am signed in as an admin adding a roster member
      Then normal working hours default to 11
      When I assign 10 normal working hours and save the member
      Then reports compare that person's completed work against 10 hours per date

    Scenario: Move a ten-hour employee to eleven hours without changing history
      Given "Sita" has a 10-hour assignment and worked 11 hours 30 minutes on 2026-12-22
      And it is 2026-12-23 in the restaurant's time zone
      When an admin schedules 11 normal hours effective from 2026-12-24
      Then the December 22 report still shows 10 assigned hours and 1 hour 30 minutes OT
      And work on December 24 uses the 11-hour assignment
      And entering a missed December 22 punch later still uses the 10-hour assignment

    Scenario: Refuse a change to historical assigned hours
      Given "Sita" has recorded attendance and it is 2026-12-23 at the branch
      When an admin attempts an hours change effective on or before 2026-12-23
      Then the change is refused and all assignments and punches remain unchanged

  Rule: Reports calculate daily worked time and qualifying OT

    Scenario: Download the selected attendance report as a PDF
      Given I am viewing a month report for "Sita" at "Riverside"
      When I choose "Download PDF"
      Then a PDF file downloads for that restaurant, person, and month
      And it includes totals, assigned hours, daily worked hours, OT, and missing-checkout warnings
      And it includes daily breakdowns even when they are collapsed on screen
      And my filters and attendance data remain unchanged

    Scenario: PDF report downloads respect branch allocations
      Given "Priya" is a captain assigned only to "Riverside"
      When she attempts to download "Hilltop" attendance as a PDF
      Then access is refused

    Scenario Outline: Apply the daily overtime threshold
      Given an employee has <normal> assigned hours
      And completed intervals total <worked> on one attendance date
      When I view that date's report
      Then the report shows <ot> OT

      Examples:
        | normal | worked    | ot       |
        | 10     | 10:45:00 | 0:00:00 |
        | 10     | 11:00:00 | 0:00:00 |
        | 10     | 11:00:01 | 1:00:01 |
        | 10     | 11:30:00 | 1:30:00 |
        | 11     | 12:00:00 | 0:00:00 |
        | 11     | 12:30:00 | 1:30:00 |

    Scenario: Sum visits without counting breaks or estimating an open checkout
      Given an employee completed 09:00–12:00 and 14:00–18:00 on one date
      And they checked in again at 19:00 without checking out
      When I view that date's report
      Then it shows 1 day worked and 7 hours worked
      And the date is flagged as incomplete without estimating further hours

    Scenario: Sum OT daily rather than applying the threshold to the whole week
      Given a 10-hour employee worked 10 hours 45 minutes on Monday and Tuesday
      When I view the week's report
      Then it shows 2 days worked and 21 hours 30 minutes worked
      And it shows zero OT
