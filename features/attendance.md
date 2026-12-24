# Branch attendance

Proposed. The [Gherkin acceptance scenarios](branch-attendance.feature) are ready for review before implementation.

## Roster

Admins use **Staff → Attendance roster** to add employees by name to a single restaurant. Employees can be on the roster without a login. A captain on the roster selects their own name to mark their attendance.

Punches refer to a permanent employee ID, so updating a name keeps the history together. Staff who leave remain visible for dates when they were on the roster.

## Daily log

**Attendance** shows the roster and punches for a selected restaurant and date. It defaults to today in the restaurant's local time. Captains can view and record punches at their assigned restaurants. Admins can view any restaurant's log and correct saved punches.

- A live check-in or checkout uses the server's current time. A missed punch can be added for the selected day, including a prior day. Its attendance time, entry time, and recording account are all retained.
- The log shows **No punches** for a roster member with no entries and **Checkout missing** for an unpaired check-in. It supports multiple check-in and checkout pairs in one day and displays them in attendance-time order.
- An admin correction requires a reason. The history keeps the prior and corrected attendance times, the correcting account, and the correction time. The original entry time and recording account are preserved.

## Implementation split

1. Add branch roster storage and management under **Staff**.
2. Add punch recording and the daily **Attendance** screen.
