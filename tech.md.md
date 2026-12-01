# tech.md

Technical decisions for the restaurant management system. Nothing here is decided yet; this file is the place to fill in as we go.

## Open decisions

- Tech stack and hosting
- Database and data model
- Authentication and role-based access (owner, manager)
- Promo code validation against the internal database
- Payment logging, with no gateway integration

## Constraints so far

- Menus vary per restaurant location, and a restaurant can hold several menus, each under a category or brand.
- Item edits after an order is placed must record a reason.
- Expenses are stored as label and amount pairs linked to the entering user.
