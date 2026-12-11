import assert from "node:assert/strict";
import { test } from "node:test";
import { fileURLToPath } from "node:url";
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { MemoryRouter, Route, Routes } from "react-router";
import { createServer } from "vite";

test("puts each remove button on its own menu card outside the menu link", async () => {
    const restaurant = { id: 7, name: "Central", location: "Downtown", table_count: 6 };
    const menus = [
        { id: 11, name: "Lunch", brand: "Riverside" },
        { id: 12, name: "Weekend", brand: null },
    ];
    const server = await createServer({
        root: fileURLToPath(new URL("../", import.meta.url)),
        envDir: false,
        optimizeDeps: { noDiscovery: true },
        server: { middlewareMode: true, watch: null, hmr: false, ws: false },
        plugins: [{
            name: "restaurant-menu-test-fixture",
            enforce: "pre",
            transform(_source, id) {
                if (id.endsWith("/src/lib/use-async.ts")) {
                    return `const data = ${JSON.stringify([restaurant, menus])};
                        let call = 0;
                        export const useAsync = () => ({ data: data[call++] });`;
                }
            },
        }],
    });

    try {
        const { RestaurantDetail } = await server.ssrLoadModule("/src/pages/restaurant-detail.tsx");
        const routes = createElement(Routes, null,
            createElement(Route, { path: "/restaurants/:restaurantId", element: createElement(RestaurantDetail) }),
        );
        const html = renderToStaticMarkup(createElement(MemoryRouter, { initialEntries: ["/restaurants/7"] }, routes));
        const cards = html.match(/<li\b[^>]*>[\s\S]*?<\/li>/g) ?? [];

        for (const menu of menus) {
            const href = `href="/menus/${menu.id}?restaurant=7"`;
            const label = `aria-label="Remove ${menu.name} from this restaurant"`;
            const card = cards.find((entry) => entry.includes(href));
            assert.ok(card, `Expected a card linking to ${menu.name}`);
            assert.match(card, /^<li\b[^>]*class="[^"]*\bring-secondary\b/, "The card border should surround the link and its remove button");
            const link = card.match(/<a\b[^>]*>[\s\S]*?<\/a>/)?.[0];
            const buttons = card.match(/<button\b[^>]*>/g) ?? [];
            assert.equal(buttons.length, 1, "Each card should have one action");
            assert.ok(buttons[0].includes(label), "The card action should identify its menu");
            assert.ok(link && !link.includes(label), "The remove button should be independent of navigation");
        }
    } finally {
        await server.close();
    }
});
