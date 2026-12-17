@menu_item_photos
Feature: Use photos supplied by menu administrators

  Scenario: Show the menu item's saved photo
    Given the menu has an item with a photo supplied by an administrator
    When I open the menu editor
    Then the editor displays the saved photo
    And the editor has no photo credits link

  Scenario: Leave a menu item without a photo
    Given the menu has an item without a saved photo
    When I open the menu editor
    Then the editor shows no photo for the item

  Scenario: Ship the menu editor without a photo credits page
    Then the frontend has no public photo credits page
