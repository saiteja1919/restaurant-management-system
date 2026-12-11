# Pending frontend issues

## Fetch menu details only where they are used

The shared catalog loader fetches full item details for every menu. The dashboard, restaurant list, and restaurant detail pages use menu assignments without displaying item counts. Keep the detail requests for the menu list, which displays counts. The other pages can load what they need through the existing API. [Catalog loader](src/lib/menu-catalog.ts)

## Review unused starter components

The app's import graph leaves 175 of 241 component source files unreferenced, including starter marketing headers, carousel components, and charts. Check test and documentation references before removing unused components and their dependencies. [Component library](src/components/)

## Run all frontend tests through one command

`npm run test:csv` runs the Cucumber scenarios. The Node tests for menu item removal and table billing use a separate command. Add `npm test` to run both suites and document it as the standard frontend check. [Package scripts](package.json) · [Frontend README](README.md)
