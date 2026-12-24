# Users and access

## Roles

- **Admin** (also called manager): sees and manages everything, including users and accounting.
- **Captain**: sees only the restaurants allocated to them, takes table orders and collects payment.

The proposed [branch attendance feature](attendance.md) uses the same restaurant allocations. Admins manage the roster and can access every branch's log. Captains can record punches for roster members at their assigned branches. Roster membership is independent of sign-in access.

## Sign-in

- `POST /auth/login` takes `username` and `password` and returns a JWT that lasts 12 hours. Send it as `Authorization: Bearer <token>`.
- A top-level middleware (`backend/auth.py`) checks the token before any route runs and returns `401` without a valid one. Only `POST /auth/login` and the API docs pages are public.
- The user is loaded on every request, so a changed role or allocation applies at once. A new password or turning off sign-in revokes existing tokens.
- Routes on the `admin` router return `403` to captains. A captain gets `404` for a restaurant, menu or bill outside their allocation.
- Tokens are signed with `JWT_SECRET` (32+ characters). Without it, a random key is created in `backend/.jwt-secret`, which is not committed.
- The first admin is created with `python create_admin.py`.

## Data model

| Table | Columns | Notes |
| :--- | :--- | :--- |
| `users` | `id`, `name`, `username` (unique, lower case), `password_hash` (salted scrypt), `role`, `is_active`, `token_version` | Users are deactivated, not deleted, so their past bills keep a name. |
| `user_restaurants` | `user_id`, `restaurant_id` | Restaurants allocated to a captain. Admins have none because they can use all. |

## FastAPI endpoints

| Endpoint | Behavior |
| :--- | :--- |
| `GET /auth/me` | The signed-in user. |
| `GET /users`, `POST /users` | Admin only. List or create users. A taken username returns `409`. |
| `PATCH /users/{user_id}` | Admin only. Change name, password, role, `is_active` or `restaurant_ids`. Admins can't demote or deactivate themselves (`409`). |
