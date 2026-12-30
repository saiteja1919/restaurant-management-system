# Branch attendance

Implemented in the backend and web app. See the [branch attendance acceptance scenarios](branch-attendance.feature) and the [frontend Gherkin scenarios](../frontend/tests/attendance.feature).

## Roster

Admins can choose **All restaurants** in the attendance roster to view every branch's staff, with restaurant names and locations beside each member. Select a single restaurant before adding a roster member. Editing from the combined list retains the member's own restaurant.

Admins use **Staff → Attendance roster** to select a restaurant and add employees there by name. **User logins** and **Attendance roster** can be collapsed independently. Employees can be on the roster without a login. A captain on the roster selects their own name to mark their attendance.

On narrow screens, the restaurant selector fits the roster panel and **Add roster member** sits beneath it. The daily log stacks its filters and shows the status and latest time beneath the employee's name.

Punches refer to a permanent employee ID, so updating a name keeps the history together. Staff who leave remain visible for dates when they were on the roster.

## Assigned working hours and history

When adding a roster member, admins set **Normal working hours**, defaulting to **11 hours per day**; staff who normally work 10 hours can be assigned 10. The setting belongs to the roster member, independently of app logins. Values must be positive and no more than 24 hours; durations are stored in whole minutes.

Editing normal hours schedules a new assignment with an explicit **Effective from** date. The date defaults to tomorrow in the restaurant's time zone and must be after today. Pending future assignments can be corrected for the same future date. Earlier assignments and all existing punches remain intact. For example, changing a 10-hour employee to 11 hours from January 1 leaves December reports using 10 hours, including when a missed December punch is entered later. The edit form shows the assignment history and any scheduled changes. Name edits do not create an hours change. Inactive members cannot receive new assignments.

Existing roster members default to 11 hours when the repeatable startup migration adds the working-minute column; existing punches, identities, and correction histories are retained. New effective-dated assignments are stored separately, with one assignment per employee and effective date.

## Attendance report

The restaurant selector offers **All restaurants**. The combined report includes only accessible branches, with the restaurant name and location on each staff summary and in the person dropdown so duplicate names can be distinguished. **All staff** and selected-person filters work for date, week, and month periods. Totals combine only accessible, filtered roster entries; separate roster IDs remain separate people. Switching restaurant scope clears the person selection and keeps the period and reference date. The URL uses `restaurant=all` to retain the combined view on reload.

Open **Attendance → Report** next to **Daily log**. Reports use the selected restaurant and are available to admins and captains who can access that restaurant, including historical reports for archived branches. Choose **All staff** or one person and select **Date**, **Week**, or **Month**, with a reference date. Defaults are all staff and today's date in the restaurant's time zone. A week runs Monday through Sunday; a month is the calendar month containing the reference date. The report shows the exact inclusive dates. Staff filters include former employees who were rostered during that period. URL filters preserve the selected branch, view, person, period, and reference date when reloading or navigating back.

Each employee summary shows **Days worked**, **Hours worked**, **OT**, and **Incomplete days**. Expand the daily breakdown to see each date's assigned hours, worked hours, OT, and whether a checkout is missing. There is one employee summary for every member rostered during the period, including those with zero completed attendance. The report also shows total staff-days worked, worked hours, and OT for the filtered selection. Staff-days are summed per person, rather than counting distinct calendar dates across employees.

Hours worked are the exact sum of completed check-in/checkout intervals for the attendance date. Breaks between pairs are excluded. Multiple pairs count as one worked day when their completed duration is positive. A check-in without checkout contributes no estimated hours; completed pairs on that date still count, and the incomplete day is flagged. No punches means zero days, hours, and OT. Existing same-day punch rules continue to apply. Authorized punch corrections update the reported worked time using the assignment that applied on that original attendance date.

### Overtime

Calculate OT per person per attendance date, after adding all completed intervals for that date. OT qualifies only when worked time is **more than one hour above** the assigned normal hours. Once it qualifies, **all** time above the assignment counts as OT; the first extra hour is included. Sum daily OT for week and month reports; never apply the threshold to the aggregate period. Calculations use integer seconds, without rounding at the threshold. Display durations as hours, minutes, and seconds when needed.

| Assigned hours | Worked hours | OT |
| --- | --- | --- |
| 10 | 10:45 | 0 |
| 10 | 11:00 | 0 |
| 10 | 11:00:01 | 1:00:01 |
| 10 | 11:30 | 1:30 |
| 11 | 12:00 | 0 |
| 11 | 12:30 | 1:30 |

### API

- `GET /attendance?day=YYYY-MM-DD` returns a combined daily log for the signed-in user's accessible restaurants. `GET /attendance/report` accepts the same period/date/person filters as branch reports and returns a combined report. These responses have `restaurant_id: null` and accessible restaurant metadata. Each daily entry retains its own recording eligibility. An unallocated or out-of-period person filter returns `404`; users with no allocated restaurants receive valid empty responses.

- `POST /attendance/roster` accepts optional `normal_work_minutes` (default `660`). Roster responses include the normal minutes applicable today, effective-dated `work_schedules`, and `schedule_change_from` (tomorrow in the restaurant time zone).
- `PATCH /attendance/roster/{member_id}` accepts `normal_work_minutes` together with `effective_from` to schedule an assignment. Both are required when either is supplied. Historical dates and today are refused. Existing name and deactivation updates remain supported.
- `GET /restaurants/{restaurant_id}/attendance/report?period=day|week|month&day=YYYY-MM-DD&member_id=ID` returns local `date_from`, `date_to`, `today`, `time_zone`, the overlapping roster for person selection, per-person summaries and daily breakdowns, and filtered totals. `day` defaults to the branch's current date, `period` defaults to `day`, and omitting `member_id` includes all staff. An inaccessible restaurant or a person outside that branch/period returns `404`; malformed dates, periods, IDs, or hours return `422`.

See [report API scenarios](../backend/tests/attendance_reports.feature) and [report UI scenarios](../frontend/tests/attendance.feature).

## Download a PDF report

**Download PDF** also supports **All restaurants** through `GET /attendance/report.pdf`. The heading and filename identify that scope, and staff summaries and daily sections identify each member's restaurant and location. It retains the loaded person/date/period filters and includes only accessible branches.

Choose **Download PDF** in **Attendance → Report** to download a PDF file directly. The export uses the loaded report's restaurant, all-staff or selected-person filter, period, and reference date. It includes the restaurant name and location, exact inclusive date range, time zone, generation time, filtered totals, per-person days/hours/OT/incomplete-day summaries, and every daily breakdown with that date's assigned hours. Collapsed screen sections are included. The PDF explains the daily OT threshold and flags missing checkouts without estimating their hours. Long reports paginate with repeating table headers and page numbers; long names wrap inside cells.

Downloading does not change filters or attendance data. The action is disabled while the report is loading or unavailable and shows progress during generation. Failures show an error and allow retry. A valid empty report can also be downloaded, showing zero totals and an explicit no-data message. The filename includes the restaurant ID, date range, period, and all-staff or person scope.

`GET /restaurants/{restaurant_id}/attendance/report.pdf` accepts the same `period`, `day`, and optional `member_id` filters as the JSON report. It returns `application/pdf` with an attachment filename and `Cache-Control: no-store`. It uses the same report calculation and access rules: authenticated admins and allocated captains only, with no access to other branches or their staff. Authentication remains in the request header. The frontend fixes the reference date to the already loaded report, so a default-date export cannot switch days at midnight.

## Daily log

Choose **All restaurants** to view staff and punches from every accessible branch together, with restaurant labels and the existing name search and date controls. Admins see all restaurants; captains see only allocated restaurants. Each punch or correction targets the member's actual restaurant. Archived branches remain readable for history, with new punching disabled. Choosing a specific restaurant restores the branch-only view.

**Attendance** shows the roster and punches for a selected restaurant and date. It defaults to today in the configured restaurant time zone. Captains can open it from the navigation or **My restaurants** and record punches at their assigned restaurants. Admins can view any restaurant's log and correct saved punches.

- A live check-in or checkout uses the server's current time. A missed punch can be added for the selected day, including a prior day. Its attendance time, entry time, and recording account are all retained.
- The log opens with one collapsed row per employee. Each row shows their name, current status, and latest punch time. Use **Search by name** within the selected branch and date.
- Expand a row to see the next attendance action and the full punch history in time order. Opening another row closes the previous one. An open check-in shows **Checked in** today and **Checkout missing** on a past date. The log supports multiple check-in and checkout pairs on the same day.
- The **Attendance date** button opens a calendar for choosing another day. **Today** returns to the restaurant's local date. In **Add missed punch** and **Correct punch time**, type a 12-hour time with or without a colon, such as `9:15` or `915`, and choose **AM** or **PM**. The clock face can fill both fields. Corrections prefill the saved time and its AM/PM value. The app converts the form value when saving, so `9:15 PM` appears as `21:15` in the log.
- An admin correction requires a reason. The history keeps the prior and corrected attendance times, the correcting account, and the correction time. The original entry time and recording account are preserved.

## Verify locally

1. Start the [backend](../backend/README.md) and [frontend](../frontend/README.md) and sign in as an admin.
2. Open **Staff**, collapse and reopen both sections, then select a restaurant under **Attendance roster** and add a member by name.
3. Sign in as a captain assigned to that restaurant. Open **Attendance**, find a member by name, and expand their row to record a check-in and checkout.
4. Pick an earlier date from the calendar. Expand an employee with no punches and use **Add missed punch**. Type `915` and select **PM**, or pick the equivalent time on the clock face. Check that the log shows a `21:15` attendance time, the entry time, and the recording account.
5. Sign in as an admin and expand that employee's row on the same date. Correct the missed punch with a reason and open **Correction history** to verify the change.
6. Add staff with 10 and 11 normal hours. Open **Attendance → Report** and verify all-staff and person filters for a date, Monday–Sunday week, and calendar month. Confirm that missing checkouts are flagged without invented time.
7. For a 10-hour person, record 11 hours and confirm zero OT, then correct the checkout to 11½ hours worked and confirm 1½ hours OT. Schedule 11 normal hours from tomorrow and confirm the earlier report stays on the 10-hour assignment.
