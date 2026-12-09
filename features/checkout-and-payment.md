# checkout-and-payment.md

## Takeaway bill finalization

`POST /orders/{order_id}/checkout` requires `order_total` as a nonnegative rupee string with up to two decimal places. The backend multiplies each active item's quantity by its saved unit price and adds the results. When the submitted amount matches, checkout saves the bill total in `order_bills` and sets the order to `checked_out` in the same transaction. The response returns `200` with `order_id`, billed `items`, and `total` as a rupee string with two decimal places.

Checkout fixes the order's active items. A retry with an amount that matches the finalized total returns the existing bill. An abandoned order, an order with no active items, or a mismatched amount returns `409`. A missing or invalid amount returns `422`.

## Requirements

- Checkout supports split payment across card, UPI, and cash.
- Payments are only logged; there is no payment gateway integration.
- A promo code can be applied at checkout (see promo-codes.md).
- Taxes and service charge are yet to be confirmed.
