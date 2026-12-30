import assert from "node:assert/strict";
import { after, before, test } from "node:test";
import { fileURLToPath } from "node:url";
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { createServer } from "vite";

let server;
let BillChargesModal;
let normalizeOptionalCharge;

before(async () => {
    server = await createServer({
        root: fileURLToPath(new URL("../", import.meta.url)),
        cacheDir: "node_modules/.vite-bill-charges-test",
        envDir: false,
        optimizeDeps: { noDiscovery: true },
        server: { middlewareMode: true, watch: null, hmr: false, ws: false },
        plugins: [{
            name: "render-modal-content",
            enforce: "pre",
            transform(_source, id) {
                if (id.endsWith("/src/components/feedback/form-modal.tsx")) {
                    return `import { createElement } from "react";
                        export const FormModal = ({ children, title, isSubmitDisabled }) => createElement("form", {},
                            createElement("h1", {}, title), children,
                            createElement("button", { disabled: isSubmitDisabled }, "Save charges"));`;
                }
            },
        }],
    });
    ({ BillChargesModal, normalizeOptionalCharge } = await server.ssrLoadModule("/src/components/billing/bill-charges-modal.tsx"));
});

after(() => server?.close());

test("normalizes optional charges without rounding or floating-point arithmetic", () => {
    for (const [input, expected] of [["", "0.00"], ["  ", "0.00"], ["0", "0.00"], ["10", "10.00"],
        [" 10.5 ", "10.50"], ["0010.05", "10.05"], ["92233720368547758.07", "92233720368547758.07"]]) {
        assert.equal(normalizeOptionalCharge(input), expected);
    }
    for (const input of ["-1", "1.001", "abc", "NaN", "Infinity", "1e2", "1.", ".5", "92233720368547758.08"]) {
        assert.equal(normalizeOptionalCharge(input), undefined, input);
    }
});

test("shows optional packaging for both order types and delivery only for takeaway", () => {
    for (const isTakeaway of [false, true]) {
        const html = renderToStaticMarkup(createElement(BillChargesModal, {
            orderId: 42, isTakeaway,
            charges: { packaging_charge: "10.00", delivery_charge: isTakeaway ? "20.00" : "0.00" },
            onClose() {}, onSaved() {},
        }));
        assert.match(html, /Packaging charges \(optional\)/);
        assert.match(html, /value="10.00"/);
        assert.doesNotMatch(html, /\brequired(?:=|\s|>)/);
        if (isTakeaway) {
            assert.match(html, /Delivery charges \(optional\)/);
            assert.match(html, /value="20.00"/);
        } else assert.doesNotMatch(html, /Delivery charges/);
    }
});

test("zero charges render as blank fields with saving enabled", () => {
    const html = renderToStaticMarkup(createElement(BillChargesModal, {
        orderId: 42, isTakeaway: true, charges: { packaging_charge: "0.00", delivery_charge: "0.00" },
        onClose() {}, onSaved() {},
    }));
    assert.equal([...html.matchAll(/value=""/g)].length, 2);
    assert.doesNotMatch(html, /<button disabled/);
});
