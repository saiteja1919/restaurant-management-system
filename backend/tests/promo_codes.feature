@takeaway_orders
Feature: Promo codes on takeaway bills

  Rule: Create promo codes

    @takeaway_payment
    Scenario: Register a promo description
      When an admin submits this promo registration
        """
        {"code":"LUNCH50","discount":"50.00","minimum_bill":"200.00","description":"Lunch special"}
        """
      Then the promo registration returns these details
        """
        {"code":"LUNCH50","discount":"50.00","minimum_bill":"200.00","description":"Lunch special"}
        """

    @takeaway_payment
    Scenario Outline: Restaurant scope can be set for flat and percentage codes
      Given the Central location of Paneer House uses the Lunch menu
      When an admin submits this promo registration for Central
        """
        <promo>
        """
      Then the promo registration returns Central as its restaurant

      Examples:
        | promo                                                                                                          |
        | {"code":"CENTRAL50","discount":"50.00"}                                                                         |
        | {"code":"CENTRAL10","type":"percentage","percentage":"10","minimum_bill":"200.00","maximum_discount":"50.00"}  |

    @takeaway_payment
    Scenario: Restaurant scope requires an existing restaurant
      When an admin submits this promo registration
        """
        {"code":"SAVE50","discount":"50.00","restaurant_id":99999}
        """
      Then the promo registration is rejected with status 404

    @takeaway_payment
    Scenario: Flat minimum is stored when provided
      When an admin submits this promo registration
        """
        {"code":"SAVE50","discount":"50.00","minimum_bill":"200"}
        """
      Then the promo registration returns these details
        """
        {"code":"SAVE50","discount":"50.00","minimum_bill":"200.00"}
        """

    @takeaway_payment
    Scenario: Flat minimum must be a nonnegative rupee amount
      When an admin submits this promo registration
        """
        {"code":"SAVE50","discount":"50.00","minimum_bill":"-1.00"}
        """
      Then the promo registration is rejected with status 422
      And the promo registration flags the invalid field "minimum_bill"

    @takeaway_payment
    Scenario: Register a percentage promo with its eligibility and discount limits
      When an admin tries to register percentage promo code "LUNCH10" for 10.125% off with a ₹200.00 minimum bill and a ₹50.00 maximum discount
      Then the registration returns percentage promo code "LUNCH10" for 10.125% off with a ₹200.00 minimum bill and a ₹50.00 maximum discount

    @takeaway_payment
    Scenario: Keep the original discount when a duplicate promo code is rejected
      Given the Central location of Paneer House uses the Lunch menu
      And Lunch offers a Paneer sandwich at ₹99.50 for Half and ₹175.00 for Full
      And Central has an in-progress takeaway order for two Half paneer sandwiches
      And an admin registered promo code "LUNCH50" for a ₹50.00 discount
      When an admin tries to register promo code "LUNCH50" for a ₹25.00 discount
      Then the promo registration is rejected with status 409
      When captains set the promo code to "LUNCH50"
      Then the order subtotal is ₹199.00 with ₹50.00 off and ₹149.00 due

    @takeaway_payment
    Scenario Outline: Reject promo code registration with an invalid discount amount
      When an admin tries to register promo code "LUNCH" for a ₹<discount> discount
      Then the promo registration is rejected with status 422

      Examples:
        | discount             |
        | 0.00                 |
        | 92233720368547758.08 |

    @takeaway_payment
    Scenario Outline: Percentage promo rejects invalid registration values
      When an admin tries to register percentage promo code "LUNCH" for <percentage>% off with a ₹<minimum> minimum bill and a ₹<maximum> maximum discount
      Then the promo registration is rejected with status 422
      And the promo registration flags the invalid field "<field>"

      Examples:
        | percentage | minimum | maximum | field            |
        | 0.00       | 200.00  | 50.00   | percentage       |
        | 100.01     | 200.00  | 50.00   | percentage       |
        | ten        | 200.00  | 50.00   | percentage       |
        | 10.00      | -1.00   | 50.00   | minimum_bill     |
        | 10.00      | 200.00  | 0.00    | maximum_discount |

  Rule: Apply promo codes to in-progress bills

    An order can have at most one active promo code. A valid replacement takes the place of the previous code.

    Background:
      Given the Central location of Paneer House uses the Lunch menu
      And Lunch offers a Paneer sandwich at ₹99.50 for Half and ₹175.00 for Full

    @takeaway_payment
    Scenario: Promo suggestions show the order restaurant's codes and conditions
      Given the Riverside location of Paneer House also uses the Lunch menu
      And Central has an in-progress takeaway order for two Half paneer sandwiches
      And these promo codes are registered for suggestions
        | scope     | promo                                                                                                        |
        | All       | {"code":"LUNCH50","discount":"50.00","minimum_bill":"200.00"}                                               |
        | Central   | {"code":"CENTRAL10","type":"percentage","percentage":"10","minimum_bill":"150.00","maximum_discount":"30.00"} |
        | Riverside | {"code":"RIVER25","discount":"25.00"}                                                                       |
      When captains open the promo suggestions
      Then the suggestions show these codes and conditions
        """
        [
          {"code":"LUNCH50","discount":"50.00","minimum_bill":"200.00","eligible":false},
          {"code":"CENTRAL10","percentage":"10","minimum_bill":"150.00","maximum_discount":"30.00","eligible":true}
        ]
        """

    @takeaway_payment
    Scenario: Promo suggestions include the registered description
      Given Central has an in-progress takeaway order for two Half paneer sandwiches
      When an admin submits this promo registration
        """
        {"code":"LUNCH50","discount":"50.00","description":"Lunch special"}
        """
      Then the promo registration returns these details
        """
        {"code":"LUNCH50","discount":"50.00","description":"Lunch special"}
        """
      When captains open the promo suggestions
      Then the suggestions show these codes and conditions
        """
        [{"code":"LUNCH50","description":"Lunch special","discount":"50.00","minimum_bill":"50.00","eligible":true}]
        """

    @takeaway_payment
    Scenario: Restaurant scope allows the code at the selected restaurant
      Given Central has an in-progress takeaway order for two Half paneer sandwiches
      When an admin submits this promo registration for Central
        """
        {"code":"CENTRAL10","type":"percentage","percentage":"10","minimum_bill":"150.00","maximum_discount":"50.00"}
        """
      Then the promo registration returns Central as its restaurant
      When captains set the promo code to "CENTRAL10"
      Then the order subtotal is ₹199.00 with ₹19.90 off and ₹179.10 due

    @takeaway_payment
    Scenario: Restaurant scope prevents replacing a global promo at another restaurant
      Given the Riverside location of Paneer House also uses the Lunch menu
      And Riverside has an in-progress takeaway order for two Half paneer sandwiches
      And an admin registered promo code "SAVE25" for a ₹25.00 discount
      And captains have applied the promo code "SAVE25"
      When an admin submits this promo registration for Central
        """
        {"code":"CENTRAL50","discount":"50.00"}
        """
      Then the promo registration returns Central as its restaurant
      When captains set the promo code to "CENTRAL50"
      Then the promo request is rejected with status 422
      When captains check out the order with subtotal "199.00" and amount due "174.00"
      Then the finalized bill shows promo "SAVE25" with ₹25.00 off and ₹174.00 due

    @takeaway_payment
    Scenario: Flat minimum qualifies at equality and is rechecked after edits
      Given Central has an in-progress takeaway order for two Half paneer sandwiches
      When an admin submits this promo registration
        """
        {"code":"SAVE50","discount":"50.00","minimum_bill":"199.00"}
        """
      Then the promo registration returns these details
        """
        {"code":"SAVE50","discount":"50.00","minimum_bill":"199.00"}
        """
      When captains set the promo code to "SAVE50"
      Then the order subtotal is ₹199.00 with ₹50.00 off and ₹149.00 due
      When captains change the Half paneer sandwich quantity to 1
      And captains view the current bill
      Then the order subtotal is ₹99.50 with ₹0.00 off and ₹99.50 due
      And the selected promo "SAVE50" is inactive with a minimum bill of ₹199.00
      When captains change the Half paneer sandwich quantity to 2
      And captains view the current bill
      Then the order subtotal is ₹199.00 with ₹50.00 off and ₹149.00 due
      And the selected promo "SAVE50" is active

    @takeaway_payment
    Scenario Outline: Flat minimum cannot waive a bill below the larger threshold
      Given Central has an in-progress takeaway order with a ₹<subtotal> subtotal
      When an admin submits this promo registration
        """
        {"code":"SAVE50","discount":"50.00","minimum_bill":"<minimum>"}
        """
      Then the promo registration returns these details
        """
        {"code":"SAVE50","discount":"50.00","minimum_bill":"<minimum>"}
        """
      When captains set the promo code to "SAVE50"
      Then the promo request is rejected with status 422
      And the promo rejection gives the minimum bill of ₹<threshold>
      When captains view the current bill
      Then the order subtotal is ₹<subtotal> with ₹0.00 off and ₹<subtotal> due

      Examples:
        | subtotal | minimum | threshold |
        | 199.99   | 200.00  | 200.00    |
        | 49.99    | 25.00   | 50.00     |

    @takeaway_payment
    Scenario: Reject a flat promo larger than the bill subtotal
      Given Central has an in-progress takeaway order with a ₹50.00 subtotal
      And an admin registered promo code "SAVE100" for a ₹100.00 discount
      When captains set the promo code to "SAVE100"
      Then the promo request is rejected with status 422
      And the promo rejection gives the minimum bill of ₹100.00
      When captains view the current bill
      Then the order subtotal is ₹50.00 with ₹0.00 off and ₹50.00 due
      When captains check out the order with total "50.00"
      Then the finalized bill shows promo null with ₹0.00 off and ₹50.00 due

    @takeaway_payment
    Scenario: Stop discounting a bill if edits reduce the subtotal below the flat discount
      Given Central has an in-progress takeaway order for two Half paneer sandwiches
      And an admin registered promo code "SAVE100" for a ₹100.00 discount
      And captains have applied the promo code "SAVE100"
      When captains change the Half paneer sandwich quantity to 1
      And captains view the current bill
      Then the order subtotal is ₹99.50 with ₹0.00 off and ₹99.50 due
      When captains check out the order with subtotal "99.50" and amount due "99.50"
      Then the bill totals ₹99.50

    @takeaway_payment
    Scenario Outline: Percentage promo calculates the discount at the minimum bill and applies the cap
      Given Central has an in-progress takeaway order for two Half paneer sandwiches
      And an admin registered percentage promo code "LUNCH" for <percentage>% off with a ₹199.00 minimum bill and a ₹<maximum> maximum discount
      When captains set the promo code to "LUNCH"
      Then the order subtotal is ₹199.00 with ₹<discount> off and ₹<due> due

      Examples:
        | percentage | maximum | discount | due    |
        | 10.00      | 50.00   | 19.90    | 179.10 |
        | 10.00      | 10.00   | 10.00    | 189.00 |
        | 2.50       | 50.00   | 4.98     | 194.02 |
        | 10.125     | 50.00   | 20.15    | 178.85 |

    @takeaway_payment
    Scenario: Percentage promo cannot replace a flat code below the minimum bill
      Given Central has an in-progress takeaway order for two Half paneer sandwiches
      And an admin registered promo code "LUNCH50" for a ₹50.00 discount
      And an admin registered percentage promo code "LUNCH10" for 10.00% off with a ₹200.00 minimum bill and a ₹50.00 maximum discount
      And captains have applied the promo code "LUNCH50"
      When captains set the promo code to "LUNCH10"
      Then the promo request is rejected with status 422
      And the promo rejection gives the minimum bill of ₹200.00
      When captains check out the order with subtotal "199.00" and amount due "149.00"
      Then the finalized bill shows promo "LUNCH50" with ₹50.00 off and ₹149.00 due

    @takeaway_payment
    Scenario: Percentage promo is recalculated when the order subtotal changes and at checkout
      Given Central has an in-progress takeaway order for two Half paneer sandwiches
      And an admin registered percentage promo code "LUNCH10" for 10.00% off with a ₹150.00 minimum bill and a ₹25.00 maximum discount
      And captains have applied the promo code "LUNCH10"
      When captains change the Half paneer sandwich quantity to 1
      And captains view the current bill
      Then the order subtotal is ₹99.50 with ₹0.00 off and ₹99.50 due
      When captains change the Half paneer sandwich quantity to 3
      And captains check out the order with subtotal "298.50" and amount due "273.50"
      Then the finalized bill shows promo "LUNCH10" with ₹25.00 off and ₹273.50 due

    @takeaway_payment
    Scenario: Finalize an order with its selected promo and collect the discounted amount
      Given Central has an in-progress takeaway order for two Half paneer sandwiches
      And an admin registered promo code "LUNCH50" for a ₹50.00 discount
      When captains set the promo code to "LUNCH50"
      Then the order subtotal is ₹199.00 with ₹50.00 off and ₹149.00 due
      When captains check out the order with subtotal "199.00" and amount due "149.00"
      Then the finalized bill shows promo "LUNCH50" with ₹50.00 off and ₹149.00 due
      When captains record a "upi" payment of ₹149.00
      Then the payment response records "upi" for ₹149.00

    @takeaway_payment
    Scenario: Keep the active discount when a replacement code is unknown
      Given Central has an in-progress takeaway order for two Half paneer sandwiches
      And an admin registered promo code "LUNCH50" for a ₹50.00 discount
      And captains have applied the promo code "LUNCH50"
      When captains set the promo code to "UNKNOWN"
      Then the promo request is rejected with status 422
      When captains check out the order with subtotal "199.00" and amount due "149.00"
      Then the finalized bill shows promo "LUNCH50" with ₹50.00 off and ₹149.00 due

    @takeaway_payment
    Scenario Outline: Lock the order and its selected promo at checkout
      Given Central has an in-progress takeaway order for two Half paneer sandwiches
      And an admin registered promo code "LUNCH50" for a ₹50.00 discount
      And an admin registered promo code "LUNCH25" for a ₹25.00 discount
      And captains have applied the promo code "LUNCH50"
      When captains check out the order with subtotal "199.00" and amount due "149.00"
      Then the bill totals ₹199.00
      And captains cannot change or abandon the checked-out order
      When captains set the promo code to <code>
      Then the promo request is rejected with status 409
      And retrying checkout with subtotal "199.00" and amount due "149.00" returns the original bill

      Examples:
        | code      |
        | null      |
        | "LUNCH25" |

    @takeaway_payment
    Scenario: Reject applying the first promo after checkout
      Given Central has a finalized takeaway bill for ₹199.00
      And an admin registered promo code "LUNCH50" for a ₹50.00 discount
      When captains set the promo code to "LUNCH50"
      Then the promo request is rejected with status 409

    @takeaway_payment
    Scenario Outline: Change the active promo code on an in-progress order
      Given Central has an in-progress takeaway order for two Half paneer sandwiches
      And an admin registered promo code "LUNCH50" for a ₹50.00 discount
      And an admin registered promo code "LUNCH25" for a ₹25.00 discount
      And captains have applied the promo code "LUNCH50"
      When captains set the promo code to <code>
      Then the order subtotal is ₹199.00 with ₹<discount> off and ₹<due> due

      Examples:
        | code      | discount | due    |
        | "LUNCH25" | 25.00    | 174.00 |
        | null      | 0.00     | 199.00 |

    @takeaway_payment
    Scenario: Reapply a promo code after removing it
      Given Central has an in-progress takeaway order for two Half paneer sandwiches
      And an admin registered promo code "LUNCH50" for a ₹50.00 discount
      And captains have applied the promo code "LUNCH50"
      When captains set the promo code to null
      Then the order subtotal is ₹199.00 with ₹0.00 off and ₹199.00 due
      When captains set the promo code to "LUNCH50"
      Then the order subtotal is ₹199.00 with ₹50.00 off and ₹149.00 due

    @takeaway_payment
    Scenario: Keep the full amount due when an invalid code is submitted after removal
      Given Central has an in-progress takeaway order for two Half paneer sandwiches
      And an admin registered promo code "LUNCH50" for a ₹50.00 discount
      And captains have applied the promo code "LUNCH50"
      When captains set the promo code to null
      Then the order subtotal is ₹199.00 with ₹0.00 off and ₹199.00 due
      When captains set the promo code to "UNKNOWN"
      Then the promo request is rejected with status 422
      When captains check out the order with total "199.00"
      Then the finalized bill shows promo null with ₹0.00 off and ₹199.00 due

    @takeaway_payment
    Scenario: Finalize the amount due after items change on a discounted order
      Given Central has an in-progress takeaway order for two Half paneer sandwiches
      And an admin registered promo code "LUNCH199" for a ₹199.00 discount
      When captains set the promo code to "LUNCH199"
      Then the order subtotal is ₹199.00 with ₹199.00 off and ₹0.00 due
      When captains change the Half paneer sandwich quantity to 3
      And captains check out the order with subtotal "298.50" and amount due "99.50"
      Then the finalized bill shows promo "LUNCH199" with ₹199.00 off and ₹99.50 due
      When captains record a "cash" payment of ₹99.50
      Then the payment response records "cash" for ₹99.50

    @takeaway_payment
    Scenario: Settle a fully discounted bill at checkout without recording a payment
      Given Central has an in-progress takeaway order for two Half paneer sandwiches
      And an admin registered promo code "LUNCH199" for a ₹199.00 discount
      When captains set the promo code to "LUNCH199"
      Then the order subtotal is ₹199.00 with ₹199.00 off and ₹0.00 due
      When captains check out the order with subtotal "199.00" and amount due "0.00"
      Then the finalized bill shows promo "LUNCH199" with ₹199.00 off and ₹0.00 due
      And the bill is settled without a payment record
      And retrying checkout with subtotal "199.00" and amount due "0.00" returns the original bill

    @takeaway_checkout
    Scenario: Reject a stale amount due after the promo changes
      Given Central has an in-progress takeaway order for two Half paneer sandwiches
      And an admin registered promo code "LUNCH50" for a ₹50.00 discount
      And an admin registered promo code "LUNCH25" for a ₹25.00 discount
      And captains have applied the promo code "LUNCH50"
      When captains set the promo code to "LUNCH25"
      Then the order subtotal is ₹199.00 with ₹25.00 off and ₹174.00 due
      When captains check out the order with subtotal "199.00" and amount due "149.00"
      Then checkout is rejected
      When captains check out the order with subtotal "199.00" and amount due "174.00"
      Then the finalized bill shows promo "LUNCH25" with ₹25.00 off and ₹174.00 due

    @takeaway_checkout
    Scenario: Require the amount due when an order has a promo code
      Given Central has an in-progress takeaway order for two Half paneer sandwiches
      And an admin registered promo code "LUNCH50" for a ₹50.00 discount
      And captains have applied the promo code "LUNCH50"
      When captains check out the order with total "199.00"
      Then the checkout request is rejected as invalid
      When captains view the saved order at Central by its invoice number
      Then the viewed order belongs to Central and is an in-progress takeaway order
