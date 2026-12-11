@menu_items_csv
Feature: Manage menu items with a CSV

  Rule: Download an empty template with default or configured price fields

    The default columns are name, category, description, image_url and one price column per default portion.
    Changing the selected portions changes the price columns in the next download.

    Background:
      Given the menu is empty

    Scenario: Download an empty template with the default fields
      When I download a CSV template
      Then the CSV columns are "name,category,description,image_url,price:standard,price:Half,price:Full"
      And the template has no item rows

    Scenario: Configure the price fields before downloading the template
      Given I choose the portions "Cup, Pot"
      When I download a CSV template
      Then the CSV columns are "name,category,description,image_url,price:Cup,price:Pot"
      And the template has no item rows

  Rule: Valid rows with distinct names and categories are new on an empty menu

    Scenario: Upload a completed template to an empty menu
      Given the menu is empty
      When I download a CSV template
      And I enter these items in the template and upload it
        | name        | category  | price:standard |
        | Masala Chai | Beverages | 40.00          |
        | Samosa      | Snacks    | 25.00          |
      Then the preview shows "new, new"

  Rule: Re-upload edited items to the same menu

    Match a row to a unique item on the selected menu by name and category, ignoring case and extra spaces.
    A valid row is an update when its description, image or portion prices differ from the saved values.
    The row's prices replace the saved portion prices. An omitted description or image column keeps that value.
    An unchanged match is marked No change. An unmatched name and category is marked New.

    Background:
      Given the menu has "Masala Chai" in "Beverages" priced at "40.00"

    Scenario: Re-upload a menu export without edits
      When I export the menu to CSV
      Then the CSV columns are "name,category,description,image_url,price:standard"
      And the first CSV row is "Masala Chai,Beverages,,,40.00"
      When I upload the downloaded CSV
      Then the preview shows "unchanged"

    Scenario: Edit an existing price and add a new portion price in an export
      When I export the menu to CSV
      And I set these prices in the exported item row
        | portion  | price |
        | standard | 45.00 |
        | Large    | 60.00 |
      And I upload the downloaded CSV
      Then the preview shows "update"
      And the row refers to the saved menu item
      And the proposed portion prices are
        | portion  | price |
        | standard | 45.00 |
        | Large    | 60.00 |

    Scenario Outline: Ignore the ID column when updating a matching item's prices
      When I preview this CSV
        """
        id,name,category,price:standard,price:double
        <id cell>,Masala Chai,Beverages,45.00,60.00
        """
      Then the preview shows "update"
      And the row refers to the saved menu item
      And the proposed portion prices are
        | portion  | price |
        | standard | 45.00 |
        | double   | 60.00 |

      Examples:
        | id cell |
        |         |
        | 9999    |

    Scenario: Update the details of the item with the matching name and category
      When I preview this CSV
        """
        name,category,description,image_url,price
        Masala Chai,Beverages,Spiced tea,https://example.com/chai.jpg,45.00
        """
      Then the preview shows "update"
      And the row refers to the saved menu item
      And the preview shows description "Spiced tea", image "https://example.com/chai.jpg" and price "45.00"

    Scenario: Recognize the same item despite case, spacing and price formatting differences
      When I preview this CSV
        """
        name,category,price
          masala  chai ,BEVERAGES,40
        """
      Then the preview shows "unchanged"
      And the row refers to the saved menu item

    Scenario: Treat a different name or category as a new item
      When I preview this CSV
        """
        name,category,price
        Ginger Chai,Beverages,40.00
        Masala Chai,Specials,40.00
        """
      Then the preview shows "new, new"

    Scenario: Keep the saved description when its column is omitted
      Given the saved item has the description "Assam tea with spices"
      When I preview this CSV
        """
        name,category,price
        Masala Chai,Beverages,45.00
        """
      Then the preview shows "update"
      And the proposed item description is "Assam tea with spices"

  Rule: Flag ambiguous updates and keep removal in the menu editor

    Background:
      Given the menu has "Masala Chai" in "Beverages" priced at "40.00"

    Scenario: Flag a row when more than one saved item matches
      Given another item on the menu has the same name and category
      When I preview this CSV
        """
        name,category,price
        Masala Chai,Beverages,45.00
        """
      Then the preview shows "error"

    Scenario: Reject a delete action in a CSV
      When I preview this CSV
        """
        name,category,price,action
        Masala Chai,Beverages,40.00,delete
        """
      Then the file is rejected for the "action" column
