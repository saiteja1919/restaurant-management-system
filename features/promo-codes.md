# promo-codes.md

## Create a promo code

Admins can select **Create promo code** on the dashboard and choose **All restaurants** or a specific restaurant. On a restaurant detail page, **Create promo code** fixes the scope to that restaurant. Both entry points offer a flat rupee discount and a percentage discount. The form calls `POST /promo-codes` with `restaurant_id` for a restaurant-specific code. The API returns `201` with the registered details. Code names are unique across restaurants, and a duplicate code returns `409`.

Flat discounts take a positive rupee amount and an optional `minimum_bill`. For example, `{"code": "LUNCH50", "discount": "50.00", "minimum_bill": "200.00"}` gives ₹50 off bills of ₹200 or more.

Percentage discounts take a rate greater than 0 and at most 100, a nonnegative minimum subtotal, and a positive maximum discount. Send the values as decimal strings. For example, `{"code": "LUNCH10", "type": "percentage", "percentage": "10.125", "minimum_bill": "200.00", "maximum_discount": "50.00"}` gives 10.125% off eligible orders, capped at ₹50.

## Apply a promo code to an order

An in-progress takeaway or dine-in order can have one promo code. Staff with access to the order can apply or replace the code with `PUT /orders/{order_id}/promo-code` and `{"code": "LUNCH50"}`. Sending `{"code": null}` removes it.

The backend checks restaurant scope and eligibility against the subtotal before the discount. A flat code requires a subtotal at least equal to the discount and any configured minimum. A percentage code requires its configured minimum subtotal. The backend rounds the resulting percentage discount to the nearest paise, rounding half a paise up, and applies the cap. An unknown or ineligible code returns `422` and preserves any code already on the order.

The `200` response returns the active `code`, subtotal as `total`, `discount`, and `amount_due`. The frontend displays the values from the backend. If edits lower the subtotal below the code's threshold, the amount due returns to the full subtotal. The code becomes effective again if the subtotal recovers before checkout.

Checkout recalculates the discount using the latest items and freezes the code and amounts. The order remains editable until checkout, even if the preview shows zero due. Promo changes after checkout or abandonment return `409`.

## Open questions

- Expiry and usage limits.
