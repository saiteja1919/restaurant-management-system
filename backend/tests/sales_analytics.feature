Feature: Sales analytics from finalized bills

  Scenario: Reconcile a split payment and an unpaid bill
    Given two finalized bills for 1000 and 500 rupees with one split payment
    When the admin reads the sales report
    Then sales are 1500 rupees with 1000 collected and 500 outstanding
    And two bills average 750 rupees with 300 Cash and 700 UPI collected

  Scenario: Filter by restaurant and count the final table
    Given finalized dine-in bills at two restaurants with a transferred order
    When the admin filters analytics to the restaurant with the transferred order
    Then only that restaurant contributes and the transferred order counts on its final table

  Scenario: Use Indian local dates and fill empty trend buckets
    Given a bill checked out shortly after midnight in India
    When the admin requests the surrounding three days
    Then the bill appears on its Indian checkout date between two zero-sales days

  Scenario: Report repeat visits and item sales without double counting
    Given repeat phone customers, anonymous customers and removed order items
    When the admin reads the sales report
    Then customer visits and spend use the normalized phone and exclude anonymous customers
    And item rankings count saved prices once and exclude removed lines

  Scenario: Restrict access and handle an empty date range
    Given two finalized bills for 1000 and 500 rupees with one split payment
    When analytics is requested by a captain and by an admin for dates without sales
    Then the captain is denied and the admin gets zero totals

  Scenario: Flag legacy bills without a checkout date
    Given a finalized bill without a checkout date
    When the admin reads the sales report
    Then the legacy bill is flagged and omitted from sales
