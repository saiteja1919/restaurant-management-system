# promo-codes.md

## Create a promo code

Admins can select **Create promo code** on the dashboard and choose **All restaurants** or a specific restaurant. On a restaurant detail page, **Create promo code** fixes the scope to that restaurant. Both entry points offer a flat rupee discount and a percentage discount with an optional description. The form calls `POST /promo-codes` with `restaurant_id` for a restaurant-specific code. The API returns `201` with the registered details. Code names are unique across restaurants, and a duplicate code returns `409`.

Flat discounts take a positive rupee amount and an optional `minimum_bill`. For example, `{"code": "LUNCH50", "discount": "50.00", "minimum_bill": "200.00"}` gives ₹50 off bills of ₹200 or more.

Percentage discounts take a rate greater than 0 and at most 100, a nonnegative minimum subtotal, and a positive maximum discount. Send the values as decimal strings. For example, `{"code": "LUNCH10", "type": "percentage", "percentage": "10.125", "minimum_bill": "200.00", "maximum_discount": "50.00"}` gives 10.125% off eligible orders, capped at ₹50.

## Apply a promo code to an order

An in-progress takeaway or dine-in order can have one promo code. Staff with access to the order can apply or replace the code with `PUT /orders/{order_id}/promo-code` and `{"code": "LUNCH50"}`. Sending `{"code": null}` removes it.

The promo dropdown loads `GET /orders/{order_id}/promo-codes`. It shows global codes and codes for the order's restaurant, with their descriptions and discount conditions. Options that fail the current bill's eligibility check are disabled. Staff can also enter a code directly.

The backend checks restaurant scope and eligibility against the subtotal before the discount. A flat code requires a subtotal at least equal to the discount and any configured minimum. A percentage code requires its configured minimum subtotal. The backend rounds the resulting percentage discount to the nearest paise, rounding half a paise up, and applies the cap. An unknown or ineligible code returns `422` and preserves any code already on the order.

The `200` application response returns the active `code`, subtotal as `total`, `discount`, and `amount_due`. If a bill edit makes its selected code ineligible, the billing endpoint returns `promo_ineligibility_reason` and the full subtotal as the amount due. The bill shows the code as inactive and displays the reason. The code becomes effective again if the subtotal recovers before checkout.

Checkout recalculates the discount using the latest items and freezes the code and amounts. The order remains editable until checkout, even if the preview shows zero due. Promo changes after checkout or abandonment return `409`.

## Open questions

- Expiry and usage limits.
