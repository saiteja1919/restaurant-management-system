# Branch attendance

Implemented in the backend and web app. See the [Gherkin acceptance scenarios](branch-attendance.feature).

## Roster

Admins use **Staff → Attendance roster** to add employees by name to a single restaurant. Employees can be on the roster without a login. A captain on the roster selects their own name to mark their attendance.

Punches refer to a permanent employee ID, so updating a name keeps the history together. Staff who leave remain visible for dates when they were on the roster.

## Daily log

**Attendance** shows the roster and punches for a selected restaurant and date. It defaults to today in the configured restaurant time zone. Captains can open it from the navigation or **My restaurants** and record punches at their assigned restaurants. Admins can view any restaurant's log and correct saved punches.

- A live check-in or checkout uses the server's current time. A missed punch can be added for the selected day, including a prior day. Its attendance time, entry time, and recording account are all retained.
- The log shows **No punches** for a roster member with no entries and **Checkout missing** for an unpaired check-in. It supports multiple check-in and checkout pairs in one day and displays them in attendance-time order.
- An admin correction requires a reason. The history keeps the prior and corrected attendance times, the correcting account, and the correction time. The original entry time and recording account are preserved.

## Verify locally

1. Start the [backend](../backend/README.md) and [frontend](../frontend/README.md) and sign in as an admin.
2. Open **Staff → Attendance roster**, add a member by name, and select their restaurant.
3. Sign in as a captain assigned to that restaurant. Open **Attendance** and record a check-in, a checkout, and a second pair for the same member.
4. Use **Add missed punch** for a member with no punches. Enter an earlier time and check that the log shows the attendance time, entry time, and recording account.
5. Sign in as an admin. Open **Attendance**, select the restaurant, and correct the missed punch with a reason. Open **Correction history** to verify the recorded change.
