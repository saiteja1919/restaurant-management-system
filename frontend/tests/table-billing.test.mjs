import assert from "node:assert/strict";
import { after, before, test } from "node:test";
import { fileURLToPath } from "node:url";
import { createServer } from "vite";

let server;
let api;
let session;
let summarizeOrderItems;

before(async () => {
    server = await createServer({
        root: fileURLToPath(new URL("../", import.meta.url)),
        configFile: false,
        envDir: false,
        define: { "import.meta.env.VITE_API_URL": JSON.stringify("/api") },
        optimizeDeps: { noDiscovery: true },
        server: { middlewareMode: true, watch: null, hmr: false, ws: false },
    });
    ({ api, session } = await server.ssrLoadModule("/src/lib/api.ts"));
    ({ summarizeOrderItems } = await server.ssrLoadModule("/src/lib/order-items.ts"));
});

after(() => server?.close());

const draft = [
    { menu_item_id: 12, portion: "Half", quantity: 2 },
    { menu_item_id: 18, portion: "Full", quantity: 1 },
    { menu_item_id: 27, portion: "Standard", quantity: 1 },
];

test("summarizes matching entries while keeping their IDs, portions, and saved prices", () => {
    const half = { id: 101, menu_item_id: 12, portion: "Half", unit_price: "99.50", quantity: 2, comment: null };
    const full = { ...half, id: 102, portion: "Full", unit_price: "175.00", quantity: 1 };
    const extraHalf = { ...half, id: 103, quantity: 1 };
    const differentPrice = { ...half, id: 104, unit_price: "110.00", quantity: 1 };
    const differentItem = { ...half, id: 105, menu_item_id: 18, quantity: 1 };

    const summaries = summarizeOrderItems([half, full, extraHalf, differentPrice, differentItem]);

    assert.deepEqual(summaries.map(({ menuItemId, portion, unitPrice, quantity }) => [menuItemId, portion, unitPrice, quantity]), [
        [12, "Half", "99.50", 3],
        [12, "Full", "175.00", 1],
        [12, "Half", "110.00", 1],
        [18, "Half", "99.50", 1],
    ]);
    assert.deepEqual(summaries.map(({ entries }) => entries.map(({ id }) => id)), [[101, 103], [102], [104], [105]]);
    assert.equal(half.quantity, 2);
});

function stubRequests(context, responses) {
    const requests = [];
    context.mock.method(session, "getToken", () => "captain-token");
    context.mock.method(globalThis, "fetch", async (url, options) => {
        requests.push({ url, method: options.method ?? "GET", body: options.body && JSON.parse(options.body) });
        const [status, body] = responses[requests.length - 1];
        return Response.json(body, { status });
    });
    return requests;
}

test("starts a new table order with the entire draft in one request", async (context) => {
    const requests = stubRequests(context, [[201, { id: 42 }]]);
    const savedCounts = [];

    await api.submitTableDraft(7, 3, null, draft, (count) => savedCounts.push(count));

    assert.deepEqual(requests, [
        { url: "/api/restaurants/7/tables/3/orders", method: "POST", body: { items: draft } },
    ]);
    assert.deepEqual(savedCounts, [draft.length]);
});

test("adds the entire draft to an open order in one request", async (context) => {
    const requests = stubRequests(context, [[201, draft.map((line, index) => ({ ...line, id: 15 + index }))]]);
    const savedCounts = [];

    await api.submitTableDraft(7, 3, 42, draft, (count) => savedCounts.push(count));

    assert.deepEqual(requests, [
        { url: "/api/orders/42/items/batch", method: "POST", body: { items: draft } },
    ]);
    assert.deepEqual(savedCounts, [draft.length]);
});

test("keeps the entire draft when a batch is rejected", async (context) => {
    const requests = stubRequests(context, [[409, { detail: "Order is no longer in progress" }]]);
    const savedCounts = [];

    await assert.rejects(
        async () => api.submitTableDraft(7, 3, 42, draft, (count) => savedCounts.push(count)),
        { message: "Order is no longer in progress" },
    );

    assert.deepEqual(requests, [
        { url: "/api/orders/42/items/batch", method: "POST", body: { items: draft } },
    ]);
    assert.deepEqual(savedCounts, []);
});

test("reads occupied tables and a checked-out table order without editing it", async (context) => {
    const tables = [{ order_id: 42, table_number: 3, status: "checked_out", item_count: 2, total: "199.00" }];
    const order = { id: 42, type: "dine_in", table_number: 3, status: "checked_out", items: [] };
    const billing = { order_id: 42, status: "checked_out", total: "199.00", amount_due: "149.00", settled: false };
    const requests = stubRequests(context, [
        [200, tables],
        [200, order],
        [200, billing],
    ]);

    assert.deepEqual(await api.listCurrentTableOrders(7), tables);
    assert.deepEqual(await api.getCurrentTableOrder(7, 3), order);
    assert.deepEqual(await api.getOrderBilling(order.id), billing);
    assert.deepEqual(requests, [
        { url: "/api/restaurants/7/tables/orders/current", method: "GET", body: undefined },
        { url: "/api/restaurants/7/tables/3/orders/current", method: "GET", body: undefined },
        { url: "/api/orders/42/billing", method: "GET", body: undefined },
    ]);
});

test("uses the checkout amount and records payment with a separate request", async (context) => {
    const checkout = { order_total: "199.00", amount_due: "149.00" };
    const payment = { method: "card", amount: "149.00" };
    const requests = stubRequests(context, [
        [200, { order_id: 42, amount_due: "149.00", settled: false }],
        [200, { order_id: 42, ...payment }],
    ]);

    await api.checkoutOrder(42, checkout);
    await api.recordOrderPayment(42, payment);

    assert.deepEqual(requests, [
        { url: "/api/orders/42/checkout", method: "POST", body: checkout },
        { url: "/api/orders/42/payment", method: "POST", body: payment },
    ]);
});

test("saves optional charges separately before finalizing the updated amount due", async (context) => {
    const charges = { packaging_charge: "10.00", delivery_charge: "20.00" };
    const preview = { ...charges, total: "199.00", discount: "0.00", amount_due: "229.00" };
    const requests = stubRequests(context, [[200, preview], [200, { order_id: 42, ...preview }]]);

    assert.deepEqual(await api.setOrderCharges(42, charges), preview);
    await api.checkoutOrder(42, { order_total: preview.total, amount_due: preview.amount_due });

    assert.deepEqual(requests, [
        { url: "/api/orders/42/charges", method: "PUT", body: charges },
        { url: "/api/orders/42/checkout", method: "POST", body: { order_total: "199.00", amount_due: "229.00" } },
    ]);
});
