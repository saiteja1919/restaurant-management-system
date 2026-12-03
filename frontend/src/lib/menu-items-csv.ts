import type { MenuItem, MenuItemInput, PortionPrices } from "./api";

/**
 * CSV format for bulk adding / updating menu items.
 *
 *   id,name,category,description,image_url,price:Half,price:Full,price:standard
 *
 * - `id` empty → a new item is added to the menu. `id` set → that item (already on this menu) is updated.
 * - Every `price:<portion>` column is one portion size. Leave a cell empty if the item has no such portion.
 *   A plain `price` column means the `standard` portion.
 * - Prices are rupees with up to two decimals (e.g. 99.50). At least one price per row.
 */

export const TEMPLATE_HEADERS = ["id", "name", "category", "description", "image_url", "price:standard", "price:Half", "price:Full"];

// Sample rows: single price, Half/Full portions, optional description / image left blank, a quoted cell with a comma.
const TEMPLATE_ROWS = [
    ["", "Masala Chai", "Beverages", "Assam tea brewed with ginger and cardamom", "", "40.00", "", ""],
    ["", "Fresh Lime Soda", "Beverages", "Sweet or salted", "", "60.00", "", ""],
    ["", "Paneer Tikka", "Starters", "Char-grilled cottage cheese with mint chutney", "", "", "180.00", "320.00"],
    ["", "Chicken 65", "Starters", "Spicy deep-fried chicken, curry leaves", "", "", "200.00", "350.00"],
    ["", "Dal Makhani", "Mains", "Slow-cooked black lentils, butter, cream", "", "", "160.00", "280.00"],
    ["", "Chicken Biryani", "Mains", "Dum-cooked basmati rice with spiced chicken, raita", "", "", "220.00", "380.00"],
    ["", "Butter Naan", "Breads", "", "", "45.00", "", ""],
    ["", "Gulab Jamun", "Desserts", "Two pieces, served warm", "", "90.00", "", ""],
];

export const TEMPLATE_FILE_NAME = "menu-items-template.csv";

export function downloadTemplate() {
    downloadCsv(TEMPLATE_FILE_NAME, templateCsv());
}

const PRICE_RE = /^[0-9]+(\.[0-9]{1,2})?$/;

export interface CsvRow {
    /** 1-based line number in the file (header is line 1). */
    line: number;
    id: number | null;
    item: MenuItemInput;
    errors: string[];
}

// ---------- CSV text <-> cells ----------

function escapeCell(value: string): string {
    return /[",\r\n]/.test(value) ? `"${value.replace(/"/g, '""')}"` : value;
}

export function toCsv(rows: string[][]): string {
    return rows.map((row) => row.map(escapeCell).join(",")).join("\r\n") + "\r\n";
}

/** RFC 4180-style parser: quoted cells, escaped quotes, commas and newlines inside quotes. */
export function parseCsv(text: string): string[][] {
    const rows: string[][] = [];
    let row: string[] = [];
    let cell = "";
    let inQuotes = false;
    const src = text.replace(/^﻿/, "");

    for (let i = 0; i < src.length; i++) {
        const ch = src[i];
        if (inQuotes) {
            if (ch === '"') {
                if (src[i + 1] === '"') {
                    cell += '"';
                    i++;
                } else inQuotes = false;
            } else cell += ch;
        } else if (ch === '"') inQuotes = true;
        else if (ch === ",") {
            row.push(cell);
            cell = "";
        } else if (ch === "\n" || ch === "\r") {
            if (ch === "\r" && src[i + 1] === "\n") i++;
            row.push(cell);
            rows.push(row);
            row = [];
            cell = "";
        } else cell += ch;
    }
    if (cell !== "" || row.length > 0) {
        row.push(cell);
        rows.push(row);
    }
    return rows.filter((r) => r.some((c) => c.trim() !== ""));
}

// ---------- template / export ----------

export function templateCsv(): string {
    return toCsv([TEMPLATE_HEADERS, ...TEMPLATE_ROWS]);
}

/** Current menu items in the import format, so they can be edited in a spreadsheet and re-imported. */
export function itemsToCsv(items: MenuItem[]): string {
    const portions: string[] = [];
    for (const item of items) for (const label of Object.keys(item.prices)) if (!portions.includes(label)) portions.push(label);
    if (portions.length === 0) portions.push("standard");

    const header = ["id", "name", "category", "description", "image_url", ...portions.map((p) => `price:${p}`)];
    const rows = items.map((item) => [
        String(item.id),
        item.name,
        item.category,
        item.description ?? "",
        item.image_url ?? "",
        ...portions.map((p) => item.prices[p] ?? ""),
    ]);
    return toCsv([header, ...rows]);
}

export function downloadCsv(filename: string, csv: string) {
    // BOM so Excel opens UTF-8 (₹, accents) correctly.
    const blob = new Blob(["﻿" + csv], { type: "text/csv;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = filename;
    a.click();
    URL.revokeObjectURL(url);
}

// ---------- validation (mirrors the backend rules) ----------

const normalizeLabel = (label: string) => label.split(/\s+/).filter(Boolean).join(" ") || "standard";

export function validatePrices(entries: [string, string][]): { prices: PortionPrices; errors: string[] } {
    const prices: PortionPrices = {};
    const errors: string[] = [];
    const seen = new Set<string>();

    for (const [rawLabel, rawAmount] of entries) {
        const amount = rawAmount.trim().replace(/^₹\s*/, "").replace(/,/g, "");
        if (amount === "") continue;
        const label = normalizeLabel(rawLabel);
        if (!PRICE_RE.test(amount)) {
            errors.push(`“${label}” price “${rawAmount.trim()}” must be a rupee amount like 99.50`);
            continue;
        }
        if (amount.split(".")[0].replace(/^0+/, "").length > 15) {
            errors.push(`“${label}” price ${rawAmount.trim()} is too large`);
            continue;
        }
        if (seen.has(label.toLowerCase())) {
            errors.push(`Portion “${label}” is listed twice`);
            continue;
        }
        seen.add(label.toLowerCase());
        prices[label] = amount;
    }
    if (Object.keys(prices).length === 0 && errors.length === 0) errors.push("Add at least one price");
    return { prices, errors };
}

export interface ParsedCsv {
    rows: CsvRow[];
    /** Problems with the file as a whole (missing columns, empty file). */
    fileErrors: string[];
}

export function parseMenuItemsCsv(text: string, itemIdsOnMenu: Set<number>): ParsedCsv {
    const cells = parseCsv(text);
    if (cells.length === 0) return { rows: [], fileErrors: ["The file is empty."] };

    const header = cells[0].map((h) => h.trim());
    const col = (name: string) => header.findIndex((h) => h.toLowerCase() === name);
    const idCol = col("id");
    const nameCol = col("name");
    const categoryCol = col("category");
    const descriptionCol = col("description");
    const imageCol = col("image_url");
    const priceCols = header
        .map((h, index) => ({ h, index }))
        .filter(({ h }) => /^price(\s*[:_-].*)?$/i.test(h))
        .map(({ h, index }) => ({ label: h.replace(/^price\s*[:_-]?\s*/i, ""), index }));

    const fileErrors: string[] = [];
    if (nameCol < 0) fileErrors.push("Missing a “name” column.");
    if (categoryCol < 0) fileErrors.push("Missing a “category” column.");
    if (priceCols.length === 0) fileErrors.push("Add at least one price column, e.g. “price:Full” or “price”.");
    if (cells.length === 1) fileErrors.push("The file has a header but no item rows.");
    if (fileErrors.length) return { rows: [], fileErrors };

    const seenIds = new Set<number>();
    const rows = cells.slice(1).map((r, i): CsvRow => {
        const get = (index: number) => (index >= 0 ? (r[index] ?? "").trim() : "");
        const errors: string[] = [];

        const rawId = get(idCol);
        let id: number | null = null;
        if (rawId) {
            id = Number(rawId);
            if (!Number.isInteger(id)) errors.push(`id “${rawId}” is not a number`);
            else if (!itemIdsOnMenu.has(id)) errors.push(`Item #${id} isn't on this menu (clear the id to add it as new)`);
            else if (seenIds.has(id)) errors.push(`Item #${id} appears more than once`);
            else seenIds.add(id);
        }

        const name = get(nameCol);
        const category = get(categoryCol);
        if (!name) errors.push("Name is required");
        if (!category) errors.push("Category is required");

        const { prices, errors: priceErrors } = validatePrices(priceCols.map(({ label, index }) => [label, get(index)]));
        errors.push(...priceErrors);

        return {
            line: i + 2,
            id: errors.length && id !== null && !Number.isInteger(id) ? null : id,
            item: { name, category, description: get(descriptionCol) || null, image_url: get(imageCol) || null, prices },
            errors,
        };
    });

    return { rows, fileErrors: [] };
}
