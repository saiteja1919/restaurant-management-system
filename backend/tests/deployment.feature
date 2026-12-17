@deployment
Feature: Hosted deployment configuration

  Scenario: The hosted frontend can sign in and read authenticated data
    Given the API allows the hosted frontend origin
    When the frontend checks whether it can send an authenticated request
    Then the API allows the preflight request before sign-in
    And the hosted frontend can sign in and read its profile
    And another origin receives no cross-origin access

  Scenario: The admin command and API use the configured database
    Given an empty database is configured in the environment
    When I create the first administrator from the command line
    Then the administrator is saved in the configured database and can sign in
