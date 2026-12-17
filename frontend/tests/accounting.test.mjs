import assert from "node:assert/strict";
import { test } from "node:test";
import { fileURLToPath } from "node:url";
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { MemoryRouter } from "react-router";
import { createServer } from "vite";

test("renders invoice breakdowns, totals, and the filter toolbar", async (context) => {
    const bill = {
        id: 27, restaurant_id: 1, invoice_number: 25, type: "dine_in", table_number: 1,
        customer_name: null, checked_out_at: null, amount_due: "350.00", upi_reference: null,
    };
    const entries = [
        { ...bill, method: "cash", amount: "100.00" },
        { ...bill, method: "card", amount: "100.00" },
        { ...bill, method: "upi", amount: "150.00" },
    ];
    const fullReport = {
        entries, has_more: false, payment_count: 3,
        total: "350.00", totals_by_method: { cash: "100.00", card: "100.00", upi: "150.00" },
    };
    const upiReport = {
        ...fullReport, payment_count: 1, total: "150.00",
        totals_by_method: { cash: "0.00", card: "0.00", upi: "150.00" },
    };
    const restaurants = [{ id: 1, name: "Central", location: "Downtown", table_count: 4 }];
    const server = await createServer({
        root: fileURLToPath(new URL("../", import.meta.url)),
        cacheDir: "node_modules/.vite-accounting-test",
        envDir: false,
        optimizeDeps: { noDiscovery: true },
        server: { middlewareMode: true, watch: null, hmr: false, ws: false },
        plugins: [{
            name: "accounting-report-fixture",
            enforce: "pre",
            transform(_source, id) {
                if (id.endsWith("/src/lib/use-async.ts")) {
                    return `export const useAsync = (_load, deps = []) => ({
                        data: deps.length === 0 ? ${JSON.stringify(restaurants)} :
                            deps[1] === "upi" ? ${JSON.stringify(upiReport)} : ${JSON.stringify(fullReport)},
                    });`;
                }
                if (id.endsWith("/src/providers/auth-provider.tsx")) {
                    return 'export const useAuth = () => ({ user: { role: "admin" } });';
                }
            },
        }],
    });

    try {
        const { Orders } = await server.ssrLoadModule("/src/pages/orders.tsx");
        const render = (url) => renderToStaticMarkup(createElement(MemoryRouter, { initialEntries: [url] },
            createElement(Orders),
        ));
        const full = render("/orders");
        const filtered = render("/orders?method=upi");

        for (const html of [full, filtered]) {
            assert.equal(html.match(/Invoice #25/g)?.length, 1);
            const breakdown = html.match(/<ul aria-label="Payment breakdown"[^>]*>([\s\S]*?)<\/ul>/)?.[1];
            assert.ok(breakdown, "Expected one visible invoice payment breakdown");
            for (const portion of ["Cash ₹100", "Card ₹100", "UPI ₹150"]) assert.ok(breakdown.includes(portion));
            assert.match(html, /₹350 paid/);
        }
        assert.equal(full.match(/Total collected<\/p>[\s\S]*?<p\b[^>]*>([^<]+)<\/p>/)?.[1], "₹350");
        assert.equal(filtered.match(/UPI collected<\/p>[\s\S]*?<p\b[^>]*>([^<]+)<\/p>/)?.[1], "₹150");

        await context.test("shows one Filters button with the filter fields closed", () => {
            const buttons = full.match(/<button\b[^>]*>[\s\S]*?<\/button>/g) ?? [];
            assert.equal(buttons.filter((button) => button.includes(">Filters<")).length, 1);
            assert.doesNotMatch(full, /<select\b|<input\b[^>]*type="date"/);
        });

        await context.test("puts every applied filter and its clear button in an outlined chip", () => {
            const html = render("/orders?restaurant=1&method=upi&from=2026-12-16&to=2026-12-17");
            const appliedFilters = html.match(/<ul\b[^>]*aria-label="Applied filters"[^>]*>([\s\S]*?)<\/ul>/)?.[1];
            assert.ok(appliedFilters, "Expected an Applied filters list beside the Filters button");
            const chips = appliedFilters.match(/<li\b[^>]*>[\s\S]*?<\/li>/g) ?? [];
            assert.equal(chips.length, 3);
            for (const filter of ["location", "payment method", "checkout date"]) {
                const chip = chips.find((item) => new RegExp(`<button\\b[^>]*aria-label="Remove ${filter} filter"`).test(item));
                assert.ok(chip, `Missing chip with clear button for ${filter}`);
                const classes = chip.match(/^<li\b[^>]*class="([^"]+)"/)?.[1].split(/\s+/) ?? [];
                assert.ok(classes.includes("border") || classes.includes("ring-1"), `Missing outline around ${filter}`);
            }
            assert.doesNotMatch(html, /<select\b|<input\b[^>]*type="date"/);
        });
    } finally {
        await server.close();
    }
});
