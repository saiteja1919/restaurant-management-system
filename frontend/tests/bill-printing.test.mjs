import assert from "node:assert/strict";
import { test } from "node:test";
import { fileURLToPath } from "node:url";
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { MemoryRouter, Route, Routes } from "react-router";
import { createServer } from "vite";

test("offers bill printing before payment and receipt printing after settlement", async () => {
    const name = "PaneerSandwichWithAnExtraLongUnbrokenItemName";
    const phone = "+919876543210";
    const email = "anjali@example.com";
    const order = {
        id: 12, invoice_number: 34, restaurant_id: 7, customer_name: "Anjali Rao", customer_phone: phone, customer_email: email,
        items: [{ id: 1, menu_item_id: 1, quantity: 2, unit_price: "99.50", portion: "Half" }],
    };
    const bill = {
        order_id: 12, total: "199.00", discount: "50.00", amount_due: "149.00", promo_code: "LUNCH50",
        status: "checked_out", checked_out_at: "2026-12-17T07:00:00Z", checked_out_by: "Ravi", settled: false, payments: [],
    };
    const server = await createServer({
        root: fileURLToPath(new URL("../", import.meta.url)),
        cacheDir: "node_modules/.vite-bill-printing-test",
        envDir: false,
        optimizeDeps: { noDiscovery: true },
        server: { middlewareMode: true, watch: null, hmr: false, ws: false },
        plugins: [{
            name: "finalized-bill-fixture",
            enforce: "pre",
            transform(_source, id) {
                if (id.endsWith("/src/providers/auth-provider.tsx")) {
                    return 'export const useAuth = () => ({ user: { role: "admin" } });';
                }
                if (!id.endsWith("/src/lib/use-async.ts")) return;
                return `
                    import { useLocation } from "react-router";
                    export const useAsync = (load, [, table]) => {
                        const { search } = useLocation();
                        const state = new URLSearchParams(search).get("state");
                        const order = { ...${JSON.stringify(order)}, table_number: table ?? null, type: table ? "dine_in" : "takeaway" };
                        const bill = ${JSON.stringify(bill)};
                        if (state === "contacts-only") order.customer_name = null;
                        if (state === "draft") bill.status = "in_progress";
                        if (state === "charges" || state === "paid-charges") Object.assign(bill, {
                            packaging_charge: "10.00", delivery_charge: table ? "0.00" : "20.00",
                            amount_due: table ? "159.00" : "179.00",
                        });
                        if (state === "paid-charges") Object.assign(bill, {
                            settled: true, payments: [{ method: "cash", amount: bill.amount_due }],
                        });
                        if (state === "paid") Object.assign(bill, {
                            settled: true,
                            payments: [{ method: "cash", amount: "99.00" }, { method: "upi", amount: "50.00", upi_reference: "UPI-EXAMPLE" }],
                        });
                        if (state === "zero") Object.assign(bill, { settled: true, amount_due: "0.00", discount: "199.00" });
                        const source = String(load);
                        const data = source.includes("getOrderBilling") ? { order, bill } :
                            source.includes("getTableLayout") ? { ranges: [[1, 5]], names: {} } :
                            source.includes("listRestaurantMenuItems") ? [{ id: 1, name: ${JSON.stringify(name)}, menu_id: 7, menu_name: "Lunch", category: "Sandwiches", prices: {} }] :
                            source.includes("getRestaurant") ? { id: 7, name: "Central" } : undefined;
                        return { data, isLoading: false, reload: async () => {} };
                    };
                `;
            },
        }],
    });

    try {
        const { TableBilling, TakeawayBilling } = await server.ssrLoadModule("/src/pages/table-billing.tsx");
        const render = (url) => renderToStaticMarkup(createElement(MemoryRouter, { initialEntries: [url] },
            createElement(Routes, null,
                createElement(Route, { path: "/restaurants/:restaurantId/tables/:table", element: createElement(TableBilling) }),
                createElement(Route, { path: "/restaurants/:restaurantId/takeaway/:orderId", element: createElement(TakeawayBilling) }),
            ),
        ));

        for (const url of ["/restaurants/7/tables/3?order=12", "/restaurants/7/takeaway/12"]) {
            const html = render(url);
            assert.match(html, />Print bill<.*>Record payment</);
            assert.match(html, /<h1 class="[^"]*\breceipt-screen-only\b[^"]*">Awaiting payment<\/h1>/);
            assert.match(html, /Invoice #34/);
            assert.match(html, /Billed by Ravi<time\b[^>]*class="block"[^>]*datetime="2026-12-17T07:00:00Z"/i);
            assert.match(html, /Amount due[\s\S]*₹149/);
            assert.ok(html.includes(name));
            assert.match(html, /<p class="text-sm text-tertiary">Anjali Rao<\/p>/);
            assert.match(html, /<p class="[^"]*\breceipt-screen-only\b[^"]*">\+919876543210 · anjali@example\.com<\/p>/);
        }

        const base = "/restaurants/7/takeaway/12?state=";
        const contactsOnly = render(`${base}contacts-only`);
        assert.doesNotMatch(contactsOnly, /Anjali Rao/);
        assert.match(contactsOnly, /<p class="[^"]*\breceipt-screen-only\b[^"]*">\+919876543210 · anjali@example\.com<\/p>/);

        const paid = render(`${base}paid`);
        assert.match(paid, />Print receipt</);
        assert.match(paid, /<h1 class="[^"]*\breceipt-screen-only\b[^"]*">₹149 received<\/h1>/);
        assert.match(paid, /<p class="[^"]*\breceipt-screen-only\b[^"]*">Cash: ₹99 · UPI: ₹50<\/p>/);
        assert.match(paid, /<div class="receipt-screen-only"><div[^>]*><p[^>]*>UPI reference UPI-EXAMPLE<\/p>/);
        assert.match(paid, /Final total<\/dt><dd[^>]*>₹149<\/dd>/);
        assert.doesNotMatch(paid, />Record payment</);

        const zero = render(`${base}zero`);
        assert.match(zero, />Print receipt</);
        assert.match(zero, /Zero balance/);
        assert.doesNotMatch(zero, />Record payment</);

        const draft = render(`${base}draft`);
        assert.match(draft, />Finalize bill</);
        assert.match(draft, />Additional charges</);
        assert.doesNotMatch(draft, />Print (bill|receipt)</);

        for (const state of ["charges", "paid-charges"]) {
            const takeaway = render(`${base}${state}`);
            assert.match(takeaway, /Packaging charges<\/dt><dd[^>]*>₹10<\/dd>/);
            assert.match(takeaway, /Delivery charges<\/dt><dd[^>]*>₹20<\/dd>/);
            assert.match(takeaway, /(?:Amount due|Final total)<\/dt><dd[^>]*>₹179<\/dd>/);
            assert.doesNotMatch(takeaway, />Additional charges</);
            const dineIn = render(`/restaurants/7/tables/3?order=12&state=${state}`);
            assert.match(dineIn, /Packaging charges<\/dt><dd[^>]*>₹10<\/dd>/);
            assert.doesNotMatch(dineIn, /Delivery charges/);
            assert.match(dineIn, /(?:Amount due|Final total)<\/dt><dd[^>]*>₹159<\/dd>/);
        }
        assert.doesNotMatch(render("/restaurants/7/takeaway/12"), /(?:Packaging|Delivery) charges/);
    } finally {
        await server.close();
    }
});
