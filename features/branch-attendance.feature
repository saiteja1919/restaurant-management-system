@attendance
Feature: Record daily attendance by restaurant branch
  Admins manage the attendance roster. Captains record punches at their assigned
  restaurants. Admins can review and correct punches at any restaurant.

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
