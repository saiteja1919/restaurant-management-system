@frontend @promo_codes
Feature: Manage promo codes in the restaurant frontend

  Rule: Create promo codes as an admin

    Scenario: Send a flat discount in rupees
      Given I am signed in as an admin
      When I open "Create promo code" on the dashboard
      And I select flat discount and enter code "LUNCH50" and discount "50.00"
      And I leave the minimum bill blank and keep "All restaurants" selected
      And I submit the form
      Then the form sends a POST request to "/promo-codes" with this body:
        """
        {"code": "LUNCH50", "discount": "50.00"}
        """
      And a successful response confirms that "LUNCH50" was created

    Scenario: Send the chosen restaurant and optional flat minimum bill
      Given I am signed in as an admin
      And the restaurant list includes Central with ID 7 and Riverside with ID 8
      When I open "Create promo code" on the dashboard
      And I select Central and enter flat code "CENTRAL50" with a discount of "50.00" and minimum bill of "200.00"
      And I submit the form
      Then the form sends a POST request to "/promo-codes" with this body:
        """
        {"code": "CENTRAL50", "discount": "50.00", "minimum_bill": "200.00", "restaurant_id": 7}
        """

    Scenario: Send a percentage with a minimum bill and maximum discount
      Given I am signed in as an admin
      When I open "Create promo code" on the dashboard
      And I select percentage discount and enter code "LUNCH10", percentage "10.125", minimum bill "200.00", and maximum discount "50.00"
      And I submit the form
      Then the form sends a POST request to "/promo-codes" with this body:
        """
        {"code": "LUNCH10", "type": "percentage", "percentage": "10.125", "minimum_bill": "200.00", "maximum_discount": "50.00"}
        """
      And a successful response confirms that "LUNCH10" was created

    Scenario: Send the chosen restaurant for a percentage discount
      Given I am signed in as an admin
      And the restaurant list includes Riverside with ID 8
      When I open "Create promo code" on the dashboard
      And I select Riverside and enter percentage code "RIVER10", percentage "10", minimum bill "200.00", and maximum discount "50.00"
      And I submit the form
      Then the form sends a POST request to "/promo-codes" with this body:
        """
        {"code": "RIVER10", "type": "percentage", "percentage": "10", "minimum_bill": "200.00", "maximum_discount": "50.00", "restaurant_id": 8}
        """

    Scenario: Create a promo code from a restaurant detail page
      Given I am signed in as an admin viewing the Central restaurant with ID 7
      When I open "Create promo code" on the restaurant detail page
      Then the form shows Central as the fixed restaurant for this code
      When I enter flat code "CENTRAL50" with a discount of "50.00" and submit the form
      Then the form sends a POST request to "/promo-codes" with this body:
        """
        {"code": "CENTRAL50", "discount": "50.00", "restaurant_id": 7}
        """

    Scenario: Send an admin-entered promo description
      Given I am signed in as an admin creating flat code "LUNCH50" for a "50.00" discount
      When I enter "Lunch special" as the description and submit the form
      Then the form sends a POST request to "/promo-codes" with this body:
        """
        {"code": "LUNCH50", "discount": "50.00", "description": "Lunch special"}
        """

    Scenario: Require a nonblank promo code
      Given I am signed in as an admin
      And I have opened the creation form and entered valid discount details
      When I leave the promo code blank
      Then the code is required and the form sends no request to create it

    Scenario Outline: Validate a flat discount
      Given I am signed in as an admin
      And I have opened the creation form for a flat discount and entered "LUNCH50"
      When I try to submit a flat discount of "<discount>"
      Then the form requires a positive rupee amount with at most two decimal places
      And the form sends no request to create the code

      Examples:
        | discount |
        | 0        |
        | -10      |
        | 10.125   |

    Scenario Outline: Validate a flat minimum bill when entered
      Given I am signed in as an admin
      And I have opened the creation form for a flat discount with valid entries
      When I try to submit a minimum bill of "<minimum>"
      Then the form requires a nonnegative rupee amount with at most two decimal places
      And the form sends no request to create the code

      Examples:
        | minimum |
        | -1.00   |
        | 200.125 |

    Scenario Outline: Validate percentage discount fields
      Given I am signed in as an admin
      And I have opened the creation form for a percentage discount with valid entries
      When I try to submit the form with "<field>" set to "<value>"
      Then the form shows "<field>" needs <requirement>
      And the form sends no request to create the code

      Examples:
        | field            | value  | requirement                             |
        | Percentage       |        | a value greater than 0 and at most 100 |
        | Percentage       | 100.01 | a value greater than 0 and at most 100 |
        | Percentage       | ten    | a numeric percentage                   |
        | Minimum bill     |        | a rupee amount                          |
        | Minimum bill     | -1     | a nonnegative rupee amount              |
        | Maximum discount |        | a positive rupee amount                 |
        | Maximum discount | 0      | a positive rupee amount                 |

    Scenario: Show a duplicate code error and retain the form entries
      Given I am signed in as an admin
      And I have entered valid promo code details
      When the creation request returns a duplicate code error
      Then the form shows that the code already exists
      And I can change the code without re-entering the discount details

    Scenario: Hide promo code creation from captains
      Given I am signed in as a captain
      When I open my home page
      Then I do not see an action to create a promo code

  Rule: Apply promo codes from the order screen

    Scenario: Pick an eligible promo from a dropdown that shows descriptions and conditions
      Given I am a captain viewing in-progress order 42
      And the promo suggestions API returns these options:
        | code      | description   | conditions                           | eligible |
        | LUNCH50   | Lunch special | ₹50 off on bills of ₹200 or more     | yes      |
        | CENTRAL10 |               | 10% off from ₹300, maximum ₹50 off   | no       |
      When I open the bill's promo form
      Then the dropdown shows each code with its description and conditions
      And "CENTRAL10" is disabled
      When I select "LUNCH50" and save
      Then the form sends a PUT request to "/orders/42/promo-code" with this body:
        """
        {"code": "LUNCH50"}
        """

    Scenario: Show when a selected promo becomes inactive after editing the bill
      Given I am a captain viewing an in-progress bill with "LUNCH50" selected
      When I reduce the subtotal to ₹150.00
      And the API returns ₹150.00 due and reports that "LUNCH50" requires a minimum bill of ₹200.00
      Then the bill shows "LUNCH50" as inactive with the reason from the API
      And the amount due shown is ₹150.00

    Scenario Outline: Send only the entered promo code when editing a bill
      Given I am a captain viewing in-progress <order type> order 42
      When I enter promo code " LUNCH10 " in the bill's promo form and save
      Then the form sends a PUT request to "/orders/42/promo-code" with this body:
        """
        {"code": "LUNCH10"}
        """
      And the bill shows the discount and amount due returned by the API

      Examples:
        | order type |
        | dine-in    |
        | takeaway   |

    Scenario: Send a null code to remove the applied promo
      Given I am a captain viewing in-progress order 42 with a promo code
      When I clear the code in the bill's promo form and save
      Then the form sends a PUT request to "/orders/42/promo-code" with this body:
        """
        {"code": null}
        """

    Scenario: Show an eligibility error returned by the API
      Given I am a captain editing a promo code on an in-progress bill
      When the API rejects the promo code as ineligible
      Then the form shows the reason returned by the API
      And the entered code remains available to correct
      And the bill keeps the last saved discount and amount due
