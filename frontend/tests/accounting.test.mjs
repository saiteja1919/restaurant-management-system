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
    const restaurants = [{ id: 1, name: "Central", location: "Downtown", table_count: 4 }, { id: 2, name: "Riverside", location: "Uptown", table_count: 4 }];
    const expenses = {
        reports: [{
            id: 1, restaurant_id: 1, label: "Cleaning supplies", spend_method: "cash", amount: "450.00",
            status: "in_review", submitted_by: "Ravi", submitted_at: "2026-12-16T10:00:00Z",
        }, {
            id: 2, restaurant_id: 1, label: "Kitchen supplies", spend_method: "upi", amount: "120.00",
            status: "rejected", incurred_by: "Sita", history: [{ id: 1, actor_name: "Audit admin", edited_at: "2026-12-17T10:00:00Z", changes: { amount: ["100", "120"], restaurant_id: ["1", "2"] }, receipt_action: "replaced" }], has_receipt: true, submitted_by_user_id: 8, submitted_by: "Ravi", submitted_at: "2026-12-15T10:00:00Z",
            description: "Supplies for the kitchen", rejection_reason: "Please include the receipt",
        }],
        has_more: true,
    };
    const summary = {
        inflow: { cash: "100.00", card: "100.00", upi: "150.00", total: "350.00" },
        outflow: { cash: "450.00", card: "0.00", upi: "0.00", total: "450.00", expenses: "450.00" },
        net_by_method: { cash: "-350.00", card: "100.00", upi: "150.00", total: "-100.00" },
        net: "-100.00",
    };
    const upiSummary = { ...summary, inflow: { cash: "0.00", card: "0.00", upi: "150.00", total: "150.00" }, net: "-300.00", net_by_method: { cash: "-450.00", card: "0.00", upi: "150.00", total: "-300.00" } };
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
                    return `export const useAsync = (load, deps = []) => ({
                        data: ["listExpenseReports", "loadExpenses"].includes(load.name) ? ${JSON.stringify(expenses)} :
                            load.name === "loadCashFlow" ? (deps[3] === "upi" ? ${JSON.stringify(upiSummary)} : ${JSON.stringify(summary)}) :
                            load.name === "loadCatalog" ? { restaurants: ${JSON.stringify(restaurants)}, menus: [], menusByRestaurant: new Map() } :
                            deps.length === 0 ? ${JSON.stringify(restaurants)} : ${JSON.stringify(fullReport)},
                    });`;
                }
                if (id.endsWith("/src/providers/auth-provider.tsx")) {
                    return 'export const useAuth = () => ({ user: { id: 5, role: "admin" } });';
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
        assert.doesNotMatch(full, /Total collected/);
        assert.doesNotMatch(filtered, /UPI collected/);
        assert.match(filtered, /Cash flow by spend method/);
        assert.match(filtered, /Overall net/);
        assert.match(filtered, /-₹300/);

        await context.test("keeps upload errors beside the receipt input and allows attachment after saving", async () => {
            const { ExpensePhotoInput, ExpenseReceipt } = await server.ssrLoadModule("/src/components/billing/expense-photo.tsx");
            const html = renderToStaticMarkup(createElement(ExpensePhotoInput, {
                value: "data:image/jpeg;base64,test",
                disabled: false,
                onChange: () => {},
                onBusyChange: () => {},
                uploadError: "Receipt upload failed. Please retry.",
            }));
            assert.match(html, /Receipt photo \(optional\)/);
            assert.match(html, /alt="Receipt preview"/);
            assert.match(html, /role="alert"[^>]*>Receipt upload failed\. Please retry\./);
            assert.doesNotMatch(html, /type="file"[^>]*disabled/);
            const saved = renderToStaticMarkup(createElement(ExpenseReceipt, { id: 1, hasReceipt: false, onChanged: () => {} }));
            assert.match(saved, /Attach receipt photo/);
            assert.match(saved, /Upload receipt/);
            assert.doesNotMatch(saved, /View receipt|Remove receipt photo/);
        });

        await context.test("shows one Filters button with the filter fields closed", () => {
            const buttons = full.match(/<button\b[^>]*>[\s\S]*?<\/button>/g) ?? [];
            assert.equal(buttons.filter((button) => button.includes(">Filters<")).length, 1);
            assert.doesNotMatch(full, /<input\b[^>]*type="date"/);
        });

        await context.test("puts every applied filter and its clear button in an outlined chip", () => {
            const html = render("/orders?restaurant=1&method=upi&from=2026-12-16&to=2026-12-17&record=invoices");
            const appliedFilters = html.match(/<ul\b[^>]*aria-label="Applied filters"[^>]*>([\s\S]*?)<\/ul>/)?.[1];
            assert.ok(appliedFilters, "Expected an Applied filters list beside the Filters button");
            const chips = appliedFilters.match(/<li\b[^>]*>[\s\S]*?<\/li>/g) ?? [];
            assert.equal(chips.length, 4);
            for (const filter of ["location", "payment method", "date", "record type"]) {
                const chip = chips.find((item) => new RegExp(`<button\\b[^>]*aria-label="Remove ${filter} filter"`).test(item));
                assert.ok(chip, `Missing chip with clear button for ${filter}`);
                const classes = chip.match(/^<li\b[^>]*class="([^"]+)"/)?.[1].split(/\s+/) ?? [];
                assert.ok(classes.includes("border") || classes.includes("ring-1"), `Missing outline around ${filter}`);
            }
            assert.doesNotMatch(html, /<input\b[^>]*type="date"/);
        });

        await context.test("shows expense reports inside Accounting alongside invoices", () => {
            assert.match(full, /Expense reports/);
            assert.match(full, /Log expense/);
            assert.match(full, /Cleaning supplies/);
            assert.match(full, /Ravi/);
            assert.match(full, /Spend method: Cash/);
            assert.match(full, /In review/);
            assert.match(full, /Approve/);
            assert.match(full, />Reject<\/span>/);
            assert.match(full, /Reimbursed expenses/);
            assert.match(full, /Edit and resubmit/);
            assert.doesNotMatch(full, /<select\b[^>]*aria-label="Expense report status"/);
        });

        await context.test("shows independent expense pagination when older reports exist", () => {
            const html = render("/orders?page=2");
            const pagination = html.match(/<nav\b[^>]*aria-label="Expense report pages"[^>]*>([\s\S]*?)<\/nav>/)?.[1];
            assert.ok(pagination);
            assert.match(pagination, />Page 1<\/span>/);
            assert.match(pagination, /disabled=""[^>]*>[\s\S]*?Newer expenses/);
            assert.match(pagination, /Older expenses/);
            assert.match(html, />Page 2<\/span>/);
        });

        await context.test("lets admins collapse the expense report list and keep Log expense accessible", async () => {
            const getToggle = (html) => (html.match(/<button\b[^>]*>[\s\S]*?<\/button>/g) ?? [])
                .find((button) => button.includes("Expense reports") || button.includes("Reimbursed expenses"));
            const expanded = getToggle(full);
            assert.ok(expanded);
            assert.match(expanded, /aria-expanded="true"/);

            const { ExpenseReports } = await server.ssrLoadModule("/src/components/billing/expense-reports.tsx");
            const collapsed = renderToStaticMarkup(createElement(ExpenseReports, {
                locationLabels: new Map([[1, "Central"]]),
                isAdmin: true,
                isExpanded: false,
                onToggle: () => {},
            }));
            const collapsedToggle = getToggle(collapsed);
            assert.match(collapsedToggle, /aria-expanded="false"/);
            const listId = collapsedToggle.match(/aria-controls="([^"]+)"/)?.[1];
            assert.ok(listId);
            const hiddenList = collapsed.indexOf(`<div id="${listId}" hidden=""`);
            const logExpense = collapsed.indexOf("Log expense");
            assert.ok(logExpense >= 0 && hiddenList > logExpense);
        });

        await context.test("filters the list by record type while keeping the cash-flow panel", () => {
            const invoices = render("/orders?record=invoices");
            const expensesOnly = render("/orders?record=expenses");
            assert.match(invoices, /Invoice #25/);
            assert.doesNotMatch(invoices, /Cleaning supplies/);
            assert.match(expensesOnly, /Cleaning supplies/);
            assert.doesNotMatch(expensesOnly, /Invoice #25/);
            for (const html of [invoices, expensesOnly]) {
                assert.equal(html.match(/>Cash flow<\/h2>/g)?.length, 1);
                assert.match(html, /aria-label="Cash flow by spend method"/);
            }
        });

        await context.test("captains can resubmit rejected expenses without approving them", async () => {
            const { MyExpenseReports } = await server.ssrLoadModule("/src/pages/my-expense-reports.tsx");
            const html = renderToStaticMarkup(createElement(MyExpenseReports));
            assert.match(html, /My expense reports/);
            assert.match(html, /Log expense/);
            assert.match(html, /Cleaning supplies/);
            assert.match(html, /Older expenses/);
            assert.match(html, /Supplies for the kitchen/);
            assert.match(html, /Please include the receipt/);
            assert.match(html, /Ravi/);
            assert.match(html, /Sita/);
            assert.match(html, /Edit history/);
            assert.match(html, /Audit admin/);
            assert.match(html, /Restaurant: Central · Downtown → Riverside · Uptown/);
            assert.doesNotMatch(html, /restaurant id: 1 → 2/);
            assert.match(html, /Receipt replaced/);
            assert.match(html, /View receipt/);
            assert.match(html, /Remove receipt photo/);
            assert.match(html, /Attach receipt photo/);
            assert.match(html, /Replace receipt photo/);
            assert.match(html, /Edit and resubmit/);
            assert.doesNotMatch(html, /Log new expense/);
            assert.doesNotMatch(html, />(Approve|Reject|Mark reimbursed)<\/span>/);
        });

        await context.test("Accounting shows inflow, expense outflow, and signed net for every method", async () => {
            const table = full.match(/<table[^>]*aria-label="Cash flow by spend method"[^>]*>([\s\S]*?)<\/table>/)?.[1];
            assert.ok(table);
            for (const label of ["Method", "Inflow", "Expenses", "Net"]) assert.ok(table.includes(`>${label}</th>`));
            const rows = table.match(/<tr[^>]*>[\s\S]*?<\/tr>/g).slice(1);
            assert.equal(rows.length, 4);
            for (const [index, expected] of [
                [0, ["Cash", "₹100", "₹450", "-₹350"]],
                [1, ["Card", "₹100", "₹0", "₹100"]],
                [2, ["UPI", "₹150", "₹0", "₹150"]],
                [3, ["Total", "₹350", "₹450", "-₹100"]],
            ]) {
                for (const value of expected) assert.ok(rows[index].includes(value), `Missing ${value} in row ${index}`);
            }
            assert.match(table, /<tfoot[^>]*>/);
            assert.match(rows[0], /text-error-primary/);
            assert.match(full, /Overall net/);
            assert.match(full, /Expenses include reimbursed reports/);
            const { formatRupees } = await server.ssrLoadModule("/src/lib/format.ts");
            assert.equal(formatRupees("-10000000000000001.25"), "-₹10,00,00,00,00,00,00,001.25");
        });

        await context.test("the home dashboard shows no Accounting totals", async () => {
            const { Dashboard } = await server.ssrLoadModule("/src/pages/dashboard.tsx");
            const html = renderToStaticMarkup(createElement(MemoryRouter, null, createElement(Dashboard)));
            assert.doesNotMatch(html, />(Cash flow|Inflow|Outflow|Net)<\/h2>/);
        });
    } finally {
        await server.close();
    }
});
