# Branch attendance

Implemented in the backend and web app. See the [branch attendance acceptance scenarios](branch-attendance.feature) and the [frontend Gherkin scenarios](../frontend/tests/attendance.feature).

## Roster

Admins use **Staff → Attendance roster** to select a restaurant and add employees there by name. **User logins** and **Attendance roster** can be collapsed independently. Employees can be on the roster without a login. A captain on the roster selects their own name to mark their attendance.

On narrow screens, the restaurant selector fits the roster panel and **Add roster member** sits beneath it. The daily log stacks its filters and shows the status and latest time beneath the employee's name.

Punches refer to a permanent employee ID, so updating a name keeps the history together. Staff who leave remain visible for dates when they were on the roster.

## Daily log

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
