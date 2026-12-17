# checkout-and-payment.md

## Bill finalization for takeaway and dine-in

`POST /orders/{order_id}/checkout` requires the pre-discount `order_total`. Clients also send the `amount_due` shown after applying a promo code. An order without a promo can be checked out with `order_total` alone. Both amounts use nonnegative rupee strings with up to two decimal places.

The backend calculates the subtotal from saved unit prices and quantities and applies the current promo to determine the amount due. For a ₹199.00 subtotal and ₹50.00 discount, the client sends `{"order_total": "199.00", "amount_due": "149.00"}`. When the submitted amounts match, checkout saves `total`, `discount`, and `amount_due` on the `order_bills` row and sets the order to `checked_out` in the same transaction.

The finalized bill also stores `checked_out_by_user_id` from the signed-in account and `checked_out_at` in UTC. A retry keeps the first successful checkout's user and timestamp. For bills finalized before attribution was added, both fields remain `NULL`.

The `200` response includes `order_id`, billed `items`, the pre-discount `total`, `promo_code`, `discount`, `amount_due`, and `settled`. Monetary values use two decimal places. `settled` reports whether the bill was settled automatically at checkout because the amount due was zero. In that case, checkout completes without a payment request or record.

Checkout locks the order details, active items, and promo code. A retry with matching amounts returns the original bill. A subtotal or amount due that differs from the backend calculation returns `409`. An abandoned order or an order with no active items also returns `409`. Missing required amounts or invalid amount strings return `422`.

## Payment recording for takeaway and dine-in

`POST /orders/{order_id}/payment` records one payment for a finalized bill with a balance due. It requires a `method` of `card`, `upi`, or `cash` and a positive `amount` as a rupee string with up to two decimal places. The amount must equal the amount due saved at checkout.

A successful request returns `200` with the saved payment record, for example `{"order_id": 42, "method": "upi", "amount": "149.00"}`. A retry with the same method and amount returns that record. An unfinalized bill, a payment amount that differs from the amount due, or a conflicting second payment returns `409`. Missing or invalid fields return `422`.

The saved payment settles the bill. The order keeps its `checked_out` status. Staff record money already collected through the chosen method.

For dine-in, a table stays occupied while its checked-out bill is unpaid. Recording payment or finalizing a zero-balance bill releases the table.

Staff can view the current or finalized amounts with `GET /orders/{order_id}/billing`. After checkout this read returns the saved bill amounts and any recorded payment. Its `settled` flag is true when payment has been recorded or checkout finalized a zero balance. The order stays locked for editing after checkout.

Staff can split the full amount across at least two of card, UPI, and cash in one submission to `POST /orders/{order_id}/payments`, for example `{"payments": [{"method": "cash", "amount": "50.00"}, {"method": "upi", "amount": "99.00"}]}`. Each method may appear once, amounts must be positive, and the sum must equal the finalized amount due. The whole allocation is saved atomically; a retry with the same allocation succeeds, and a different allocation returns `409`. The billing response includes a `payments` array for both split and single-method payments. The receipt shows the amount for each method.

Both order lists and the billing read return `checked_out_at` for accessible orders. Admins also receive `checked_out_by`, the name of the user who finalized the bill, when known. Captain responses omit that field, and neither role receives the stored user ID. The Orders list, bill view, and receipt display the billing time when available.

Staff can enter an optional `upi_reference` while recording a UPI payment, including the UPI portion of a split payment. References are trimmed and limited to 100 characters. A reference is included in payment and billing responses when present. Resubmitting a payment with the same method and amount, or the same split allocation, returns the saved reference.

## Accounting

Admins open **Accounting** at `/orders` and see finalized bills from all locations. **Filters** opens the location, payment method, and checkout date controls. Applying the selection shows each active filter next to the button in its own outlined chip. The × inside a chip clears that filter and refreshes the list and totals. Admins can open an invoice from the report or choose **Order history** in the same page. Captains see **Orders**, with access limited to their assigned restaurants.

The admin-only `GET /accounting` accepts optional `restaurant_id` and a single `method` filter. The Accounting list shows one entry per invoice, with all payment amounts visible together. `page` and `limit` apply to invoices, with 50 per page by default and a maximum of 100. The API returns each payment portion of an included invoice, so a filter matches an invoice without hiding its other portions. The totals at the top cover all matching payments across pages. With a method selected, the total covers collections by that method.

**Checkout from** and **Checkout to** include the selected dates in the browser's local time. Either end can be left blank. The API accepts `checked_out_from` as an inclusive timestamp and `checked_out_before` as an exclusive timestamp, both with a time zone. The date range applies to the invoice list and the totals across all matching pages. Clear both dates to include older bills with no recorded checkout time.

With all payment methods selected, Accounting also shows bills awaiting payment and bills settled at checkout with zero due. Invoices are sorted by order creation and display the existing checkout time when known.

Captains can correct an existing UPI reference on a settled receipt at an assigned restaurant. Admins can add, correct, or clear a reference. `PATCH /orders/{order_id}/payments/upi-reference` accepts a nonblank `upi_reference`, or `null` for an admin clearing it. A correction records the signed-in user and UTC edit time. An invoice without a recorded UPI payment returns `409`.

When a reference was left blank, a captain submits it for review from the receipt with `POST /orders/{order_id}/payments/upi-reference-requests`. Admins see pending requests in Accounting and decide them with `PATCH /orders/{order_id}/payments/upi-reference-requests/{request_id}`. Approval saves the reference, and rejection lets staff submit a corrected request. The payment amount, method, and settlement remain the same throughout.

See the [accounting scenarios](../backend/tests/accounting.feature).

## Deferred decisions

- Taxes and service charges.
- Whether to sort by checkout time or record a separate payment timestamp for sorting.
