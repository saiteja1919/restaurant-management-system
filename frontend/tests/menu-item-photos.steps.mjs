import assert from "node:assert/strict";
import { existsSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { AfterAll, BeforeAll, Given, Then, When } from "@cucumber/cucumber";
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { MemoryRouter, Route, Routes } from "react-router";
import { createServer } from "vite";

const url = "https://example.com/chai.jpg";
const item = { id: 42, name: "Masala Chai", menu_id: 7, category: "Beverages", prices: { standard: "40.00" }, in_default: true };
const menus = {
    7: { id: 7, name: "Lunch", items: [{ ...item, image_url: url }] },
    8: { id: 8, name: "Dinner", items: [{ ...item, menu_id: 8, image_url: null }] },
};
let server;
let MenuDetail;

BeforeAll({ timeout: 60_000 }, async () => {
    server = await createServer({
        root: fileURLToPath(new URL("../", import.meta.url)),
        envDir: false,
        optimizeDeps: { noDiscovery: true },
        server: { middlewareMode: true, watch: null, hmr: false, ws: false },
        plugins: [{
            name: "menu-photo-fixture",
            enforce: "pre",
            transform(_source, id) {
                if (id.endsWith("/src/lib/use-async.ts")) {
                    return `const menus = ${JSON.stringify(menus)};
                        export const useAsync = (load, [menuId] = []) => ({ data: String(load).includes("getMenu") ? menus[menuId] : undefined });`;
                }
            },
        }],
    });
    ({ MenuDetail } = await server.ssrLoadModule("/src/pages/menu-detail.tsx"));
});

AfterAll(() => server?.close());

Given("the menu has an item with a photo supplied by an administrator", function () { this.menuId = 7; });
Given("the menu has an item without a saved photo", function () { this.menuId = 8; });

When("I open the menu editor", function () {
    this.html = renderToStaticMarkup(createElement(
        MemoryRouter,
        { initialEntries: [`/menus/${this.menuId}`] },
        createElement(Routes, null, createElement(Route, { path: "/menus/:menuId", element: createElement(MenuDetail) })),
    ));
    assert.match(this.html, /Masala Chai/);
});

Then("the editor displays the saved photo", function () { assert.ok(this.html.includes(`src="${url}"`)); });
Then("the editor shows no photo for the item", function () { assert.doesNotMatch(this.html, /<img\b/); });
Then("the editor has no photo credits link", function () { assert.doesNotMatch(this.html, /image-credits\.html/); });
Then("the frontend has no public photo credits page", function () {
    assert.equal(existsSync(new URL("../public/image-credits.html", import.meta.url)), false);
});
