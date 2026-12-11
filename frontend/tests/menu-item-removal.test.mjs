import assert from "node:assert/strict";
import { test } from "node:test";
import { fileURLToPath } from "node:url";
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { MemoryRouter, Route, Routes } from "react-router";
import { createServer } from "vite";

test("offers a remove action for an existing item on the menu page", async () => {
    const menu = {
        id: 7,
        name: "Lunch",
        items: [{ id: 42, menu_id: 7, name: "Masala Chai", category: "Beverages", prices: { standard: "40.00" } }],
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
                    return `export const useAsync = () => ({ data: ${JSON.stringify(menu)} });`;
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
    } finally {
        await server.close();
    }
});
