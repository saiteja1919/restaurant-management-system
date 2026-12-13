import assert from "node:assert/strict";
import { test } from "node:test";
import { fileURLToPath } from "node:url";
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { MemoryRouter, Route, Routes } from "react-router";
import { createServer } from "vite";

test("offers removal for active menu items and restoration for discontinued items", async () => {
    const menu = {
        id: 7,
        name: "Lunch",
        items: [
            { id: 42, menu_id: 7, name: "Masala Chai", category: "Beverages", prices: { standard: "40.00" }, is_discontinued: false, in_default: true },
            {
                id: 43,
                menu_id: 7,
                name: "Lemon Tea",
                category: "Beverages",
                description: "Black tea with fresh lemon",
                prices: { Cup: "35.00", Pot: "65.00" },
                is_discontinued: true,
            },
        ],
    };
    const server = await createServer({
        root: fileURLToPath(new URL("../", import.meta.url)),
        envDir: false,
        optimizeDeps: { noDiscovery: true },
        server: { middlewareMode: true, watch: null, hmr: false, ws: false },
        plugins: [{
            name: "menu-test-fixture",
            enforce: "pre",
            transform(_source, id) {
                if (id.endsWith("/src/lib/use-async.ts")) {
                    // Only the menu itself has data; the restaurant price lookups stay empty.
                    return `export const useAsync = (load) => ({ data: String(load).includes("getMenu") ? ${JSON.stringify(menu)} : undefined, reload: async () => {} });`;
                }
            },
        }],
    });

    try {
        const { MenuDetail } = await server.ssrLoadModule("/src/pages/menu-detail.tsx");
        const page = createElement(
            MemoryRouter,
            { initialEntries: ["/menus/7"] },
            createElement(Routes, null, createElement(Route, { path: "/menus/:menuId", element: createElement(MenuDetail) })),
        );
        const html = renderToStaticMarkup(page);

        assert.ok(html.includes("Masala Chai"), "The menu item should be visible");
        assert.ok(html.includes('aria-label="Remove Masala Chai"'), "The item should have an accessible removal button");
        assert.ok(html.includes('aria-label="Restore Lemon Tea"'), "The discontinued item should have an accessible restoration button");
        assert.ok(!html.includes('aria-label="Remove Lemon Tea"'), "The discontinued item should be excluded from the active item list");
        const discontinued = html.slice(html.indexOf("<details"), html.indexOf("</details>"));
        assert.match(discontinued, /Black tea with fresh lemon/);
        assert.match(discontinued, /Cup<\/span><span[^>]*>₹35<\/span>/);
        assert.match(discontinued, /Pot<\/span><span[^>]*>₹65<\/span>/);
    } finally {
        await server.close();
    }
});
