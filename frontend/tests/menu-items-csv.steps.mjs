import assert from "node:assert/strict";
import { fileURLToPath } from "node:url";
import { AfterAll, BeforeAll, Given, Then, When } from "@cucumber/cucumber";
import { createServer } from "vite";

let server;
let csv;

BeforeAll(async () => {
    server = await createServer({
        root: fileURLToPath(new URL("../", import.meta.url)),
        configFile: false,
        envDir: false,
        optimizeDeps: { noDiscovery: true },
        server: { middlewareMode: true, watch: null, hmr: false, ws: false },
    });
    csv = await server.ssrLoadModule("/src/lib/menu-items-csv.ts");
});

AfterAll(() => server?.close());

Given("the menu is empty", function () {
    this.items = [];
});

Given("I choose the portions {string}", function (portions) {
    this.portions = csv.addPortions([], portions.split(","));
});

Given("the menu has {string} in {string} priced at {string}", function (name, category, price) {
    this.items = [
        {
            id: 42,
            menu_id: 7,
            name,
            category,
            description: null,
            image_url: null,
            prices: { standard: price },
        },
    ];
});

Given("another item on the menu has the same name and category", function () {
    this.items.push({ ...this.items[0], id: 43 });
});

Given("the saved item has the description {string}", function (description) {
    this.items[0].description = description;
});

When("I download a CSV template", function () {
    const portions = this.portions ?? csv.initialPortions(this.items);
    this.cells = csv.parseCsv(csv.templateCsv(portions));
});

When("I export the menu to CSV", function () {
    this.cells = csv.parseCsv(csv.itemsToCsv(this.items));
});

function previewCsv(world, text) {
    const { rows, fileErrors } = csv.parseMenuItemsCsv(text);
    world.preview = csv.checkRows(rows, world.items);
    world.fileErrors = fileErrors;
}

When("I preview this CSV", function (text) {
    previewCsv(this, text);
});

When("I enter these items in the template and upload it", function (table) {
    const [columns] = this.cells;
    const newRows = table.hashes().map((item) => columns.map((column) => item[column] ?? ""));
    previewCsv(this, csv.toCsv([...this.cells, ...newRows]));
});

When("I set these prices in the exported item row", function (table) {
    const file = csv.openCsv("menu-items.csv", csv.toCsv(this.cells));
    const prices = table.rows();
    const portions = csv.addPortions(file.portions, prices.map(([portion]) => portion));
    this.cells = csv.parseCsv(csv.withPortions(file, portions).csv);
    const [headers, row] = this.cells;
    for (const [portion, price] of prices) row[headers.indexOf(`price:${portion}`)] = price;
});

When("I upload the downloaded CSV", function () {
    previewCsv(this, csv.toCsv(this.cells));
});

Then("the CSV columns are {string}", function (columns) {
    assert.deepEqual(this.cells[0], columns.split(","));
});

Then("the template has no item rows", function () {
    assert.equal(this.cells.length - 1, 0);
});

Then("the first CSV row is {string}", function (row) {
    assert.deepEqual(this.cells[1], row.split(","));
});

Then("the preview shows {string}", function (actions) {
    assert.deepEqual(this.fileErrors, []);
    assert.deepEqual(this.preview.map(csv.rowAction), actions.split(", "));
});

Then("the row refers to the saved menu item", function () {
    assert.equal(this.preview[0].id, this.items[0].id);
});

Then("the preview shows description {string}, image {string} and price {string}", function (description, image, price) {
    const changes = this.preview[0].changes.map(({ field, to }) => [field, to]);
    assert.deepEqual(Object.fromEntries(changes), { Description: description, Image: image, standard: price });
});

Then("the proposed item description is {string}", function (description) {
    assert.equal(this.preview[0].item.description, description);
});

Then("the proposed portion prices are", function (table) {
    assert.deepEqual(this.preview[0].item.prices, Object.fromEntries(table.rows()));
});

Then("the file is rejected for the {string} column", function (column) {
    assert.deepEqual(this.preview, []);
    assert.ok(this.fileErrors.some((error) => error.startsWith(`Column “${column}”`)), this.fileErrors.join("\n"));
});
