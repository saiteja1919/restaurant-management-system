import type { MenuItem, MenuItemInput, PortionPrices } from "./api";

/**
 * CSV format for bulk adding / updating menu items.
 *
 *   id,name,category,description,image_url,price:standard,price:Half,price:30 ml,price:1 L
 *
 * - `id` empty → a new item is added to the menu. `id` set → that item (already on this menu) is updated.
 * - Every `price:<portion>` column is one portion size, with any label. Leave a cell empty if the item has no such portion.
 *   A plain `price` column means the `standard` portion.
 * - Prices are rupees with up to two decimals (e.g. 99.50). At least one price per row.
 */

const BASE_HEADERS = ["id", "name", "category", "description", "image_url"];

export const DEFAULT_PORTIONS = ["standard", "Half", "Full"];

/** Quick starting points; any other portion label works too. */
export const PORTION_PRESETS = [
    { name: "Food", portions: DEFAULT_PORTIONS },
    { name: "Spirits", portions: ["30 ml", "60 ml", "90 ml"] },
    { name: "Bottles & cans", portions: ["330 ml", "500 ml", "650 ml", "1 L"] },
];

interface SampleItem {
    name: string;
    category: string;
    description: string;
    prices: PortionPrices;
}

// A sample appears in the template when all of its portions were chosen.
const SAMPLE_ITEMS: SampleItem[] = [
    { name: "Masala Chai", category: "Beverages", description: "Assam tea brewed with ginger and cardamom", prices: { standard: "40.00" } },
    { name: "Fresh Lime Soda", category: "Beverages", description: "Sweet or salted", prices: { standard: "60.00" } },
    { name: "Paneer Tikka", category: "Starters", description: "Char-grilled cottage cheese with mint chutney", prices: { Half: "180.00", Full: "320.00" } },
    { name: "Chicken 65", category: "Starters", description: "Spicy deep-fried chicken, curry leaves", prices: { Half: "200.00", Full: "350.00" } },
    { name: "Dal Makhani", category: "Mains", description: "Slow-cooked black lentils, butter, cream", prices: { Half: "160.00", Full: "280.00" } },
    { name: "Chicken Biryani", category: "Mains", description: "Dum-cooked basmati rice with spiced chicken, raita", prices: { Half: "220.00", Full: "380.00" } },
    { name: "Butter Naan", category: "Breads", description: "", prices: { standard: "45.00" } },
    { name: "Gulab Jamun", category: "Desserts", description: "Two pieces, served warm", prices: { standard: "90.00" } },
    { name: "House Whisky", category: "Spirits", description: "Served neat or on the rocks", prices: { "30 ml": "150.00", "60 ml": "280.00", "90 ml": "400.00" } },
    { name: "Lager Beer", category: "Beer", description: "", prices: { "330 ml": "180.00", "650 ml": "320.00" } },
    { name: "Mineral Water", category: "Soft drinks", description: "", prices: { "500 ml": "20.00", "1 L": "35.00" } },
];

export const TEMPLATE_FILE_NAME = "menu-items-template.csv";

export function downloadTemplate(portions: string[]) {
    downloadCsv(TEMPLATE_FILE_NAME, templateCsv(portions));
}

const PRICE_RE = /^[0-9]+(\.[0-9]{1,2})?$/;

export interface CsvRow {
    /** 1-based line number in the file (header is line 1). */
    line: number;
    id: number | null;
    item: MenuItemInput;
    errors: string[];
    /** Set when this new item would repeat a name and category: why it won't be added. */
    duplicate?: string;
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

/** Template with one price column per portion, and sample rows that use them. */
export function templateCsv(portions: string[] = DEFAULT_PORTIONS): string {
    const keys = portions.map((p) => p.toLowerCase());
    const row = ({ name, category, description, prices }: SampleItem) => {
        const byKey = new Map(Object.entries(prices).map(([label, amount]) => [label.toLowerCase(), amount]));
        return ["", name, category, description, "", ...keys.map((k) => byKey.get(k) ?? "")];
    };

    const samples = SAMPLE_ITEMS.filter((s) => Object.keys(s.prices).every((label) => keys.includes(label.toLowerCase())));
    const covered = new Set(samples.flatMap((s) => Object.keys(s.prices).map((label) => label.toLowerCase())));
    const uncovered = portions.filter((p) => !covered.has(p.toLowerCase()));
    if (uncovered.length) {
        samples.push({
            name: "Example item",
            category: "Example category",
            description: "Replace this row with your own item",
            prices: Object.fromEntries(uncovered.map((p) => [p, "100.00"])),
        });
    }
    return toCsv([[...BASE_HEADERS, ...portions.map((p) => `price:${p}`)], ...samples.map(row)]);
}

/** Adds labels to a portion list, tidying spaces and skipping blanks and repeats (ignoring case). */
export function addPortions(portions: string[], labels: string[]): string[] {
    const result = [...portions];
    for (const raw of labels) {
        if (!raw.trim()) continue;
        const label = normalizeLabel(raw);
        if (!result.some((p) => p.toLowerCase() === label.toLowerCase())) result.push(label);
    }
    return result;
}

/** Every portion label used by these items, in first-seen order. */
export function portionsOf(items: MenuItem[]): string[] {
    return addPortions([], items.flatMap((item) => Object.keys(item.prices)));
}

/** Current menu items in the import format, so they can be edited in a spreadsheet and re-imported. */
export function itemsToCsv(items: MenuItem[]): string {
    const portions: string[] = [];
    for (const item of items) for (const label of Object.keys(item.prices)) if (!portions.includes(label)) portions.push(label);
    if (portions.length === 0) portions.push("standard");

    const header = [...BASE_HEADERS, ...portions.map((p) => `price:${p}`)];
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

/** The `price` / `price:<portion>` columns of a header row. */
function priceColumns(header: string[]): { label: string; index: number }[] {
    return header
        .map((h, index) => ({ h: h.trim(), index }))
        .filter(({ h }) => /^price(\s*[:_-].*)?$/i.test(h))
        .map(({ h, index }) => ({ label: normalizeLabel(h.replace(/^price\s*[:_-]?\s*/i, "")), index }));
}

// ---------- changing the portion columns of an existing file ----------

export interface EditableCsv {
    fileName: string;
    cells: string[][];
    portions: string[];
}

/** Opens a CSV so its portion columns can be changed. Throws an Error with a readable message if it isn't a menu items file. */
export function openCsv(fileName: string, text: string): EditableCsv {
    const cells = parseCsv(text);
    if (cells.length === 0) throw new Error("The file is empty.");
    const names = cells[0].map((h) => h.trim().toLowerCase());
    if (!names.includes("name") || !names.includes("category")) {
        throw new Error("This doesn't look like a menu items CSV: it needs “name” and “category” columns.");
    }
    return { fileName, cells, portions: addPortions([], priceColumns(cells[0]).map((c) => c.label)) };
}

/**
 * The same file with exactly these portion columns. Rows and all other columns are kept, new portions start empty.
 * A column named just “30 ml” becomes `price:30 ml` when that portion is added.
 */
export function withPortions({ cells, portions: original }: EditableCsv, portions: string[]): { csv: string; removedPrices: number } {
    const [header, ...rows] = cells;
    const wanted = new Map(portions.map((p) => [p.toLowerCase(), p]));
    const had = new Set(original.map((p) => p.toLowerCase()));
    const priceLabels = new Map(priceColumns(header).map((c) => [c.index, c.label.toLowerCase()]));

    const columns: { title: string; index: number }[] = [];
    const placed = new Set<string>();
    let removedPrices = 0;

    header.forEach((title, index) => {
        const priceLabel = priceLabels.get(index);
        if (priceLabel !== undefined) {
            if (wanted.has(priceLabel)) {
                columns.push({ title, index });
                placed.add(priceLabel);
            } else removedPrices += rows.filter((r) => (r[index] ?? "").trim()).length;
            return;
        }
        const key = normalizeLabel(title).toLowerCase();
        const isUnprefixedPortion = title.trim() !== "" && !BASE_HEADERS.includes(key) && wanted.has(key) && !had.has(key) && !placed.has(key);
        if (isUnprefixedPortion) placed.add(key);
        columns.push({ title: isUnprefixedPortion ? `price:${wanted.get(key)}` : title, index });
    });
    for (const [key, label] of wanted) if (!placed.has(key)) columns.push({ title: `price:${label}`, index: -1 });

    return { csv: toCsv([columns.map((c) => c.title), ...rows.map((r) => columns.map((c) => r[c.index] ?? ""))]), removedPrices };
}

// ---------- last portions used for a template ----------

const portionsKey = (menuId?: number) => `rms.template-portions.${menuId ?? "any"}`;

export function rememberPortions(portions: string[], menuId?: number) {
    localStorage.setItem(portionsKey(menuId), JSON.stringify(portions));
}

/** The portions last downloaded (for this menu) plus any its items use, or the defaults. */
export function initialPortions(items: MenuItem[], menuId?: number): string[] {
    let remembered: string[] = [];
    try {
        remembered = JSON.parse(localStorage.getItem(portionsKey(menuId)) ?? "[]");
    } catch {
        // Unreadable value: fall back to the items or defaults.
    }
    const portions = addPortions(remembered, portionsOf(items));
    return portions.length ? portions : DEFAULT_PORTIONS;
}

// ---------- duplicates (the API applies the same rule) ----------

const tidy = (s: string) => s.split(/\s+/).filter(Boolean).join(" ").toLowerCase();
const duplicateKey = (item: { name: string; category: string }) => JSON.stringify([tidy(item.name), tidy(item.category)]);

/** Marks new rows whose name and category are already on the menu (after this file's updates) or earlier in the file. */
export function markDuplicates(rows: CsvRow[], items: MenuItem[]): CsvRow[] {
    const valid = rows.filter((r) => r.errors.length === 0);
    const updates = new Map(valid.filter((r) => r.id !== null).map((r) => [r.id, r.item]));
    const taken = new Map(items.map((i) => [duplicateKey(updates.get(i.id) ?? i), "Already on this menu"]));

    return rows.map((r) => {
        if (r.id !== null || r.errors.length > 0) return r;
        const key = duplicateKey(r.item);
        const duplicate = taken.get(key);
        if (duplicate) return { ...r, duplicate };
        taken.set(key, `Same as row ${r.line}`);
        return r;
    });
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
    const priceCols = priceColumns(header);

    const fileErrors: string[] = [];
    if (nameCol < 0) fileErrors.push("Missing a “name” column.");
    if (categoryCol < 0) fileErrors.push("Missing a “category” column.");
    if (priceCols.length === 0) fileErrors.push("Add at least one price column, e.g. “price:Full” or “price”.");
    // Don't silently drop a column such as "30 ml" that was meant to be a price.
    header.forEach((h, index) => {
        const isKnown = BASE_HEADERS.includes(h.toLowerCase()) || priceCols.some((p) => p.index === index);
        if (h && !isKnown && cells.slice(1).some((r) => (r[index] ?? "").trim())) {
            fileErrors.push(`Column “${h}” isn't recognised. If it's a portion, rename it to “price:${h}”; otherwise remove it.`);
        }
    });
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
