@quick_launch
Feature: Quick launch for local development

  Scenario: Start both development servers in separate Windows terminals
    When I run the launcher from outside the project directory
    Then each development server starts in its own terminal from its project folder
