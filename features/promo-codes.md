# promo-codes.md

## Promo codes on in-progress takeaway and dine-in orders

An admin can register a code with `POST /promo-codes`, for example `{"code": "LUNCH50", "discount": "50.00"}`. The discount is a positive flat rupee amount. The API returns `201` with the registered code and discount. A duplicate code returns `409`.

While an order is in progress, staff with access to it can apply or replace its code with `PUT /orders/{order_id}/promo-code` and `{"code": "LUNCH50"}`. Sending `{"code": null}` removes the current code. Staff can reapply a removed code, and the backend checks every submitted code against the database.

The `200` response previews the active `code`, the current order subtotal as `total`, the applied `discount`, and the `amount_due`. An unknown code returns `422` and preserves the active promo, if any. Removing the code restores the current subtotal as the amount due.

Checkout recalculates the discount using the latest items and freezes the code and amounts. The order remains editable until checkout, even if the preview shows zero due. Promo changes after checkout or abandonment return `409`.

## Open questions

- Expiry, usage limits, and minimum bill value.
- Percentage discounts.
