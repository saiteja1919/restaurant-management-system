@frontend @orders
Feature: Print finalized bills and receipts

  Scenario Outline: Print the finalized bill before recording payment
    Given I have an in-progress <order type> order with a balance due
    When I successfully finalize the bill
    Then "Print bill" is available immediately, before "Record payment"
    When I choose "Print bill"
    Then the print preview shows the finalized invoice and the amount due
    And the print preview omits the "Awaiting payment" status
    When I close the print preview
    Then the order still awaits payment
    And I can print the bill again or record the payment separately

    Examples:
      | order type |
      | dine-in    |
      | takeaway   |

  Scenario: Reopen and print a finalized unpaid bill
    Given an invoice was finalized and still has a balance due
    When I reopen that invoice
    Then "Print bill" is available with the saved invoice number and amounts

  Scenario: Print a receipt after payment is recorded
    Given I have a finalized bill with a balance due
    When I record a split cash and UPI payment with a UPI reference
    Then "Print receipt" is available
    And the print preview shows the same invoice number and the final total
    And it omits payment methods, payment amounts, and the UPI reference
    And it omits the amount received heading

  Scenario: Print a receipt when checkout settles a zero-balance bill
    Given I have an in-progress order with a zero balance
    When I successfully finalize the bill
    Then "Print receipt" is available immediately
    And the print preview shows the invoice number and a zero balance

  Scenario: Print the invoice details without browser headers and footers
    Given I am an admin viewing a finalized invoice with customer details, item quantities, a discount, and saved billing attribution
    When I open its print preview
    Then the printout includes the restaurant name, invoice number, and table or takeaway label
    And it includes the saved billing time, item quantities, line totals, subtotal, discount, and final amount
    And it includes each nonzero packaging charge and, for takeaway, each nonzero delivery charge
    And the final amount includes the saved charges
    And the "Billed by" name and the saved billing date and time appear on separate lines
    And it omits the browser print timestamp, page title, page URL, page numbers, and application controls

  Scenario: Print the customer name without contact details
    Given a finalized invoice has a customer name, phone number, and email address
    When I open its print preview
    Then the printout includes the customer name
    And it omits the customer phone number and email address

  Scenario: Omit customer details when only contact details are saved
    Given a finalized invoice has a customer phone number and email address but no customer name
    When I open its print preview
    Then the printout omits the customer details

  @manual
  Scenario: Fit long values within the printable width of a 58 mm roll
    Given the printer driver is configured for its 58 mm roll
    And the bill has a long item name, a long customer name, and an unbroken discount code
    When I print the bill
    Then the long values wrap within the printer's printable area
    And each line amount and the final amount remain readable and complete

  @manual
  Scenario: Keep the final items and totals when the order crosses a print page boundary
    Given the printer driver is configured for its 58 mm roll
    And the finalized order has enough items to exceed one print page
    When I print the bill
    Then all items print in order across the page boundary
    And the final item and the complete totals are visible on the printout

  @manual
  Scenario Outline: Print directly to a paired 58 mm Bluetooth printer
    Given a 58 mm ESC/POS printer with Bluetooth Classic Serial Port Profile is paired with my Android phone
    And I have opened the app over HTTPS in Chrome 138 or newer
    And I am viewing a <document> with a discount, a long item name, and enough items for a long receipt
    When I choose "Print via Bluetooth (58 mm)" and select the printer in Chrome's device picker
    Then the printer prints the invoice number, all items in order, the discount, and the <total label>
    And the long item name wraps within the printable area
    And the rupee symbol and amounts are legible and complete
    And the printout omits customer contact details and payment references

    Examples:
      | document              | total label |
      | finalized unpaid bill | Amount due  |
      | paid receipt          | Final total |

  Scenario Outline: Return to billing immediately after recording payment
    Given I am collecting payment for a finalized <order type> bill
    When the full balance is successfully recorded using <payment>
    Then the payment dialog closes
    And the paid receipt screen is no longer displayed
    And I see <billing screen> ready for the next bill

    Examples:
      | order type | payment          | billing screen                    |
      | dine-in    | a single method  | the location's table billing page |
      | dine-in    | split methods    | the location's table billing page |
      | takeaway   | a single method  | a fresh takeaway bill             |
      | takeaway   | split methods    | a fresh takeaway bill             |

  Scenario: Keep the payment dialog available when recording payment fails
    Given I am collecting payment for a finalized bill
    When recording the payment fails
    Then I see the payment error
    And I can correct or retry the payment without leaving the bill

  Scenario: Reprint a paid receipt from Orders
    Given payment was recorded and I was returned to billing
    When I open Orders and select the paid invoice
    Then the saved paid receipt is displayed
    And I can print that receipt again
