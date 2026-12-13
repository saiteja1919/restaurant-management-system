import assert from "node:assert/strict";
import { after, before, test } from "node:test";
import { fileURLToPath } from "node:url";
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { MemoryRouter } from "react-router";
import { createServer } from "vite";

let server;
let api;
let session;
let preparePromoCode;
let formatPromoConditions;

before(async () => {
    server = await createServer({
        root: fileURLToPath(new URL("../", import.meta.url)),
        envDir: false,
        define: { "import.meta.env.VITE_API_URL": JSON.stringify("/api") },
        optimizeDeps: { noDiscovery: true },
        server: { middlewareMode: true, watch: null, hmr: false, ws: false },
    });
    ({ api, session } = await server.ssrLoadModule("/src/lib/api.ts"));
    ({ preparePromoCode, formatPromoConditions } = await server.ssrLoadModule("/src/lib/promo-code.ts"));
});

after(() => server?.close());

const values = { code: " LUNCH10 ", description: "", discount: "50.00", percentage: "10.125", minimum_bill: "200.00", maximum_discount: "50.00" };

test("the admin dashboard has a promo code creation action", async () => {
    const { Dashboard } = await server.ssrLoadModule("/src/pages/dashboard.tsx");
    const html = renderToStaticMarkup(createElement(MemoryRouter, null, createElement(Dashboard)));
    const buttons = html.match(/<button\b[^>]*>[\s\S]*?<\/button>/g) ?? [];
    assert.ok(buttons.some((button) => button.includes(">Create promo code<")), "Expected a Create promo code button");
});

test("sends a precise percentage and the limits as decimal strings", async (context) => {
    const expected = { code: "LUNCH10", type: "percentage", percentage: "10.125", minimum_bill: "200.00", maximum_discount: "50.00" };
    const result = preparePromoCode("percentage", values);
    assert.deepEqual(result, { input: expected });

    context.mock.method(session, "getToken", () => "admin-token");
    const fetch = context.mock.method(globalThis, "fetch", async () => Response.json(expected, { status: 201 }));
    assert.deepEqual(await api.createPromoCode(result.input), expected);
    assert.equal(fetch.mock.callCount(), 1);
    const [url, request] = fetch.mock.calls[0].arguments;
    assert.equal(url, "/api/promo-codes");
    assert.equal(request.method, "POST");
    assert.equal(request.headers.Authorization, "Bearer admin-token");
    assert.deepEqual(JSON.parse(request.body), expected);
});

test("uses the flat discount payload and requires a nonblank code and a positive rupee amount", () => {
    assert.deepEqual(preparePromoCode("flat", { ...values, minimum_bill: " " }), { input: { code: "LUNCH10", discount: "50.00" } });
    for (const discount of ["0", "-10", "10.125"]) {
        const result = preparePromoCode("flat", { ...values, code: " ", discount });
        assert.deepEqual(Object.keys(result.fieldErrors), ["code", "discount"]);
    }
});

test("sends a restaurant ID for either discount type and validates an optional flat minimum", () => {
    assert.deepEqual(preparePromoCode("flat", values, 7), {
        input: { code: "LUNCH10", discount: "50.00", restaurant_id: 7, minimum_bill: "200.00" },
    });
    assert.deepEqual(preparePromoCode("flat", { ...values, minimum_bill: "" }, 7), {
        input: { code: "LUNCH10", discount: "50.00", restaurant_id: 7 },
    });
    assert.deepEqual(preparePromoCode("percentage", values, 8), {
        input: { code: "LUNCH10", type: "percentage", percentage: "10.125", minimum_bill: "200.00", maximum_discount: "50.00", restaurant_id: 8 },
    });
    for (const minimum_bill of ["-1.00", "200.125"]) {
        const result = preparePromoCode("flat", { ...values, minimum_bill });
        assert.deepEqual(Object.keys(result.fieldErrors), ["minimum_bill"]);
    }
});

test("validates the percentage and both money fields independently", () => {
    for (const percentage of ["", "0", "ten", "100.0000000000000001"]) {
        const result = preparePromoCode("percentage", { ...values, percentage });
        assert.deepEqual(Object.keys(result.fieldErrors), ["percentage"]);
    }
    for (const percentage of ["100.000", "0.000001"]) {
        assert.equal(preparePromoCode("percentage", { ...values, percentage }).input.percentage, percentage);
    }
    const result = preparePromoCode("percentage", { ...values, minimum_bill: "-1", maximum_discount: "0" });
    assert.deepEqual(Object.keys(result.fieldErrors), ["minimum_bill", "maximum_discount"]);
    assert.equal(preparePromoCode("percentage", { ...values, minimum_bill: "0" }).input.minimum_bill, "0");
});

test("includes a description when provided and formats the backend's discount conditions", () => {
    const flat = { code: "LUNCH10", discount: "50.00", minimum_bill: "200.00", description: "Lunch special" };
    assert.deepEqual(preparePromoCode("flat", { ...values, description: " Lunch special " }), { input: flat });
    assert.equal(formatPromoConditions(flat), "₹50 off · Minimum bill ₹200");
    assert.equal(
        formatPromoConditions({ percentage: "10.125", minimum_bill: "200.00", maximum_discount: "50.00" }),
        "10.125% off · Minimum bill ₹200 · Maximum discount ₹50",
    );
});

test("loads promo suggestions for the order", async (context) => {
    const suggestions = [{ code: "LUNCH50", description: "Lunch special", discount: "50.00", minimum_bill: "200.00", eligible: false }];
    context.mock.method(session, "getToken", () => "captain-token");
    const fetch = context.mock.method(globalThis, "fetch", async () => Response.json(suggestions));

    assert.deepEqual(await api.listOrderPromoSuggestions(42), suggestions);
    const [url, request] = fetch.mock.calls[0].arguments;
    assert.equal(url, "/api/orders/42/promo-codes");
    assert.equal(request.headers.Authorization, "Bearer captain-token");
});
