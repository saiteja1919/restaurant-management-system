# Table billing and accounting

Implements dine-in orders from [orders.md](orders.md) and single-method payment from [checkout-and-payment.md](checkout-and-payment.md). Takeaway, split payment, card, promo codes, taxes and refunds are not implemented.

## Rules

- A table has at most one open bill. The first order opens it.
- Only items on a menu assigned to the restaurant can be ordered. Names and prices are copied to the bill, so later menu edits don't change it.
- Every quantity change is kept in `bill_changes` with the user, time and reason. Removing items needs a reason from the user. Removing the last item voids the bill and frees the table.
- Payment needs the customer's name and mobile number. The customer, the accounting entry and closing the bill are saved together or not at all.
- The payment request includes the total the guest was shown. If the bill has changed, the API returns `409` and records nothing.
- Payments are only recorded; there is no payment gateway.

## Data model

| Table | Columns |
| :--- | :--- |
| `customers` | `id`, `name`, `phone` (unique, with country code), `created_at` |
| `bills` | `id`, `restaurant_id`, `table_number`, `status` (`open`, `paid`, `void`), `opened_at`, `opened_by` |
| `bill_items` | `id`, `bill_id`, `menu_item_id`, `name`, `portion`, `unit_price`, `quantity` |
| `bill_changes` | `id`, `bill_item_id`, `old_quantity`, `new_quantity`, `reason`, `changed_by`, `changed_at` |
| `accounting` | `id`, `bill_id` (unique), `restaurant_id`, `customer_id`, `method` (`upi`, `cash`), `amount`, `upi_reference`, `received_by`, `received_at` |

Amounts are whole paise in the database and decimal rupee strings in the API. Times are UTC.

## FastAPI endpoints

| Endpoint | Behavior |
| :--- | :--- |
| `GET /restaurants/{id}/bills` | Open bills, one per occupied table. |
| `POST /restaurants/{id}/tables/{table_number}/items` | Add items to the table's bill, opening one if needed. |
| `GET /bills/{id}` | A bill with its items and payment. |
| `PATCH /bills/{id}/items/{bill_item_id}` | Lower a quantity (`0` removes the item) with a `reason`. |
| `POST /bills/{id}/payment` | Record the payment and close the bill. |
| `GET /accounting` | Admin only. Payments, newest first, filtered by restaurant, method and time, with cash and UPI totals. |
