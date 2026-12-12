@frontend @orders
Feature: View checkout details on an invoice

  Background:
    Given Ravi billed Central's takeaway invoice 2 at 12:30

  Scenario: Show an admin who billed an invoice
    Given I am signed in as an admin
    When I open Orders
    Then invoice 2 shows Ravi's name and the billing time
    When I open invoice 2
    Then the bill shows the same name and billing time

  Scenario: Show the assigned captain the time of billing
    Given I am signed in as the captain assigned to Central
    When I open Orders and select Central
    Then invoice 2 shows the billing time without a staff name
    When I open invoice 2
    Then the bill shows the billing time without a staff name
