import { memo, useCallback, useEffect, useMemo, useRef, useState } from "react";
import { AlertCircle, CheckCircle, FileDownload02, Upload01 } from "@untitledui/icons";
import { Heading as AriaHeading } from "react-aria-components";
import { FileUploadDropZone } from "@/components/application/file-upload/file-upload-base";
import { Dialog, Modal, ModalOverlay } from "@/components/application/modals/modal";
import { Badge } from "@/components/base/badges/badges";
import { Button } from "@/components/base/buttons/button";
import { CloseButton } from "@/components/base/buttons/close-button";
import { Input } from "@/components/base/input/input";
import { InlineError } from "@/components/feedback/error-banner";
import { FeaturedIcon } from "@/components/foundations/featured-icon/featured-icon";
import { RestaurantScope, type Scope, initialScope, isScopeEmpty } from "@/components/menus/restaurant-scope";
import { TemplateBuilder } from "@/components/menus/template-builder";
import { MenuImageUpload } from "@/components/menus/image-upload";
import { ApiError, MAX_BATCH_ITEMS, type MenuItem, api } from "@/lib/api";
import { formatRupees, plural } from "@/lib/format";
import {
    type CsvRow,
    type CsvValues,
    type ItemChange,
    type RowError,
    checkRows,
    parseMenuItemsCsv,
    rowAction,
    sortByAction,
    validatePrices,
} from "@/lib/menu-items-csv";
import { cx } from "@/utils/cx";

interface ImportItemsModalProps {
    isOpen: boolean;
    onOpenChange: (isOpen: boolean) => void;
    menu: { id: number; name: string };
    /** The default menu's items. */
    items: MenuItem[];
    /** Restaurants serving the menu. With none, rows change the menu only. */
    restaurants?: { id: number; name: string }[];
    /** The restaurant being viewed: chosen at the start. */
    restaurantId?: number;
    onImported: () => void;
}

type Stage = "pick" | "preview" | "importing" | "finished";

const slug = (s: string) =>
    s
        .toLowerCase()
        .replace(/[^a-z0-9]+/g, "-")
        .replace(/^-|-$/g, "");

const ActionBadge = ({ row }: { row: CsvRow }) => {
    switch (rowAction(row)) {
        case "update":
            return (
                <Badge color="blue" size="sm">
                    Update
                </Badge>
            );
        case "new":
            return (
                <Badge color="success" size="sm">
                    New
                </Badge>
            );
        case "error":
            return (
                <Badge color="error" size="sm">
                    Error
                </Badge>
            );
        case "duplicate":
            return (
                <Badge color="warning" size="sm">
                    Duplicate
                </Badge>
            );
        case "unchanged":
            return (
                <Badge color="gray" size="sm">
                    No change
                </Badge>
            );
    }
};

const ChangeLine = ({ change: { field, isPrice, from, to } }: { change: ItemChange }) => {
    const show = (value: string) => (isPrice ? formatRupees(value) : value);
    return (
        <li className="wrap-anywhere">
            <span className="text-tertiary">{isPrice && field === "standard" ? "Price" : field}: </span>
            {from && <span className="text-quaternary line-through">{show(from)}</span>}
            {from && <span className="text-tertiary"> → </span>}
            <span className="font-medium text-primary">{to ? show(to) : "removed"}</span>
            {!from && <span className="text-tertiary"> (added)</span>}
        </li>
    );
};

const Messages = ({ errors }: { errors: RowError[] }) =>
    errors.map(({ field, message }) => (
        <p key={field + message} className="text-sm text-error-primary">
            {message}
        </p>
    ));

interface EditableCellsProps {
    row: CsvRow;
    errors: RowError[];
    onEdit: (line: number, changes: Partial<CsvValues>) => void;
}

/** Every edit re-checks all rows; only those whose values or messages differ need to render again. */
const isSameRow = (a: EditableCellsProps, b: EditableCellsProps) =>
    a.row.values === b.row.values && a.row.duplicate === b.row.duplicate && a.onEdit === b.onEdit && JSON.stringify(a.errors) === JSON.stringify(b.errors);

/** The Item and Prices cells of a row that had errors, as inputs, so it can be fixed without going back to the file. */
const EditableCells = memo(({ row: { line, values, duplicate }, errors, onEdit }: EditableCellsProps) => {
    const onChange = (changes: Partial<CsvValues>) => onEdit(line, changes);
    const on = (field: RowError["field"]) => errors.filter((e) => e.field === field);
    const hasNoPrice = values.prices.every((p) => !p.amount.trim());

    return (
        <>
            <td className="min-w-52 px-3 py-2.5">
                <div className="flex flex-col gap-1.5">
                    <Input
                        size="sm"
                        aria-label={`Row ${line} name`}
                        placeholder="Item name"
                        value={values.name}
                        onChange={(name) => onChange({ name })}
                        isInvalid={on("name").length > 0}
                    />
                    <Messages errors={on("name")} />
                    <Input
                        size="sm"
                        aria-label={`Row ${line} category`}
                        placeholder="Category"
                        value={values.category}
                        onChange={(category) => onChange({ category })}
                        isInvalid={on("category").length > 0}
                    />
                    <Messages errors={on("category")} />
                    <Messages errors={on("item")} />
                    {duplicate && <p className="text-warning-primary">{duplicate}</p>}
                </div>
            </td>
            <td className="min-w-60 px-3 py-2.5">
                <div className="flex flex-col gap-1.5">
                    {values.prices.map(({ label, amount }, index) => (
                        <div key={index} className="flex items-center gap-2">
                            <span className="w-20 shrink-0 wrap-anywhere text-tertiary">{label === "standard" ? "Price" : label}</span>
                            <Input
                                size="sm"
                                aria-label={`Row ${line} ${label} price in rupees`}
                                placeholder="₹ 0.00"
                                inputMode="decimal"
                                value={amount}
                                onChange={(next) => onChange({ prices: values.prices.map((p, i) => (i === index ? { ...p, amount: next } : p)) })}
                                isInvalid={
                                    on("price").length > 0 && (hasNoPrice || (amount.trim() !== "" && validatePrices([[label, amount]]).errors.length > 0))
                                }
                            />
                        </div>
                    ))}
                    <Messages errors={on("price")} />
                </div>
            </td>
        </>
    );
}, isSameRow);

EditableCells.displayName = "EditableCells";

/** What importing does for each choice of where the rows apply. */
function scopeSummary(scope: Scope, restaurants: { id: number; name: string }[]): string {
    if (scope.all) return "Rows change the default menu and every restaurant on it. New items are sold at every restaurant.";
    const names = restaurants
        .filter((r) => scope.ids.includes(r.id))
        .map((r) => r.name)
        .join(", ");
    if (!names && !scope.includeDefault) return "";
    if (!names)
        return "Rows change only the default menu. Every restaurant keeps selling items as it does now, and new items are added as discontinued at every restaurant.";
    if (scope.includeDefault)
        return `Rows change the default menu and ${names}. The other restaurants keep selling items as they do now. New items are sold only at ${names}.`;
    return `Rows change the items only at ${names}; the default menu stays as it is, and portions must be ones the menu already has. New items are added to the menu and sold only at ${names}.`;
}

export const ImportItemsModal = ({ isOpen, onOpenChange, menu, items, restaurants = [], restaurantId, onImported }: ImportItemsModalProps) => {
    const [stage, setStage] = useState<Stage>("pick");
    const [uploadedImages, setUploadedImages] = useState<Record<string, string>>({});
    const [imageBusy, setImageBusy] = useState(false);
    const [scope, setScope] = useState<Scope>(initialScope());
    /** With one restaurant chosen on its own, the preview compares rows with that restaurant's version. */
    const single = !scope.all && !scope.includeDefault && scope.ids.length === 1 ? scope.ids[0] : undefined;
    const chosenIds = useMemo(() => (scope.all ? [] : scope.ids), [scope]);
    /** Each chosen restaurant's version of the menu's items, so a row with a restaurant's own name still matches its item. */
    const [versions, setVersions] = useState<Record<number, MenuItem[]>>({});
    const [restaurantError, setRestaurantError] = useState<string>();
    const [fileName, setFileName] = useState("");
    const [values, setValues] = useState<CsvValues[]>([]);
    /** The menu when the file was opened. `items` reloads after the import and would then match every row. */
    const [baseline, setBaseline] = useState<MenuItem[]>([]);
    /** Row lines in display order. Fixed while editing, so a row doesn't move as soon as it becomes valid. */
    const [order, setOrder] = useState<number[]>([]);
    /** Lines of rows that had errors: shown as inputs, also once they are fixed. */
    const [editable, setEditable] = useState<Set<number>>(new Set());
    const [isEdited, setIsEdited] = useState(false);
    /** Lines the API skipped because someone else added the item since this page loaded. */
    const [skippedLines, setSkippedLines] = useState<Set<number>>(new Set());
    const [fileErrors, setFileErrors] = useState<string[]>([]);
    /** Row line → why the API rejected it. */
    const [failures, setFailures] = useState<Record<number, RowError[]>>({});
    const [summary, setSummary] = useState<{ created: number; updated: number }>();
    const [importError, setImportError] = useState<string>();

    const tableRef = useRef<HTMLTableElement>(null);

    useEffect(() => {
        if (isOpen) {
            setStage("pick");
            setScope(restaurants.length ? initialScope(restaurantId) : initialScope());
            setVersions({});
            setRestaurantError(undefined);
            setFileName("");
            setValues([]);
            setIsEdited(false);
            setFileErrors([]);
            setFailures({});
            setSummary(undefined);
            setImportError(undefined);
        }
    }, [isOpen]);

    // Loaded once per restaurant while the dialog is open, so they stay as they were before the import, like `baseline`.
    useEffect(() => {
        const missing = chosenIds.filter((id) => !(id in versions));
        if (!isOpen || missing.length === 0) return;
        let isCurrent = true;
        Promise.all(missing.map((id) => api.listRestaurantMenuItems(id, true))).then(
            (lists) => {
                if (!isCurrent) return;
                setRestaurantError(undefined);
                setVersions((all) => ({ ...all, ...Object.fromEntries(missing.map((id, i) => [id, lists[i].filter((item) => item.menu_id === menu.id)])) }));
            },
            (error: Error) => isCurrent && setRestaurantError(error.message),
        );
        return () => {
            isCurrent = false;
        };
    }, [isOpen, chosenIds, versions, menu.id]);
    const isLoadingRestaurant = chosenIds.some((id) => !(id in versions)) && !restaurantError;
    // Rows match the default menu's items and the chosen restaurants' versions. For a row's changes, the later entry for an id wins.
    const matchWith = useMemo(() => {
        const theirs = chosenIds.flatMap((id) => versions[id] ?? []);
        return single !== undefined ? [...baseline, ...theirs] : [...theirs, ...baseline];
    }, [baseline, chosenIds, versions, single]);
    /** Every chosen restaurant's version, and the default menu when it is changed too: a row differing from any of them is saved. */
    const otherVersions = useMemo(
        () => [...chosenIds.map((id) => versions[id] ?? []), ...(scope.all || scope.includeDefault ? [baseline] : [])],
        [chosenIds, versions, scope, baseline],
    );
    const singleName = restaurants.find((r) => r.id === single)?.name;

    const rows = useMemo(
        () => checkRows(values, matchWith, otherVersions).map((r) => (skippedLines.has(r.line) ? { ...r, duplicate: "Already on this menu" } : r)),
        [values, matchWith, otherVersions, skippedLines],
    );
    const displayRows = useMemo(() => {
        if (stage === "finished") return sortByAction(rows);
        const byLine = new Map(rows.map((r) => [r.line, r]));
        return order.flatMap((line) => byLine.get(line) ?? []);
    }, [rows, order, stage]);
    const countOf = (action: ReturnType<typeof rowAction>) => rows.filter((r) => rowAction(r) === action).length;
    const newCount = countOf("new");
    const updateCount = countOf("update");
    const invalidRows = countOf("error");
    const duplicateRows = countOf("duplicate");
    const unchangedRows = countOf("unchanged");
    // Only these are sent to the API.
    const validRows = rows.filter((r) => ["new", "update"].includes(rowAction(r)));

    const readFile = async (files: FileList) => {
        const file = files[0];
        if (!file) return;
        setFileName(file.name);
        const parsed = parseMenuItemsCsv(await file.text());
        const missing = parsed.rows.filter((row) => row.image_url && !/^https?:\/\//i.test(row.image_url) && !uploadedImages[row.image_url]);
        if (missing.length) {
            setFileErrors([`Upload images matching these filenames first: ${missing.map((row) => row.image_url).join(", ")}`]);
            return;
        }
        parsed.rows.forEach((row) => { if (row.image_url && uploadedImages[row.image_url]) row.image_url = uploadedImages[row.image_url]; });
        const theirs = chosenIds.flatMap((id) => versions[id] ?? []);
        const checked = checkRows(parsed.rows, single !== undefined ? [...items, ...theirs] : [...theirs, ...items]);
        setValues(parsed.rows);
        setBaseline(items);
        setOrder(sortByAction(checked).map((r) => r.line));
        setEditable(new Set(checked.filter((r) => r.errors.length > 0).map((r) => r.line)));
        setIsEdited(false);
        setSkippedLines(new Set());
        setFailures({});
        setImportError(undefined);
        setFileErrors(parsed.fileErrors);
        setStage(parsed.fileErrors.length ? "pick" : "preview");
    };

    const editRow = useCallback((line: number, changes: Partial<CsvValues>) => {
        setValues((all) => all.map((v) => (v.line === line ? { ...v, ...changes } : v)));
        setFailures(({ [line]: _, ...others }) => others);
        setIsEdited(true);
    }, []);

    const showFirstError = () => {
        const row = tableRef.current?.querySelector("tr[data-invalid-row]");
        row?.scrollIntoView({ block: "center" });
        (row?.querySelector<HTMLElement>("input[aria-invalid=true]") ?? row?.querySelector("input"))?.focus({ preventScroll: true });
    };

    const runImport = async () => {
        setStage("importing");
        setImportError(undefined);
        setFailures({});

        // One request: the API saves every row in a single transaction, or none of them.
        try {
            const entries = validRows.map((r) => (r.id === null ? r.item : { id: r.id, ...r.item }));
            const only = restaurants.length && !scope.all ? { restaurant_ids: scope.ids, update_default: !!scope.includeDefault } : undefined;
            const result = await api.saveMenuItems(menu.id, entries, only);
            setSkippedLines(new Set(result.skipped.map((index) => validRows[index].line)));
            setSummary({ created: result.created, updated: result.updated });
            setStage("finished");
            onImported();
        } catch (err) {
            const e = err as ApiError;
            const failed: Record<number, RowError[]> = {};
            for (const issue of e.issues ?? []) {
                const [, , index, ...field] = issue.loc;
                const row = typeof index === "number" ? validRows[index] : undefined;
                if (!row) continue;
                const message = issue.msg.replace(/^Value error, /, "");
                const name = field[0];
                if (name === "id") {
                    (failed[row.line] ??= []).push({ field: "item", message: "The matched item could not be updated. Refresh the menu and try again." });
                } else if (name === "prices") {
                    (failed[row.line] ??= []).push({ field: "price", message });
                } else if (name === "name" || name === "category") {
                    (failed[row.line] ??= []).push({ field: name, message });
                } else {
                    const where = field.filter((f) => typeof f === "string" && f !== "prices").join(" ");
                    (failed[row.line] ??= []).push({ field: "price", message: where ? `${where}: ${message}` : message });
                }
            }
            setFailures(failed);
            setEditable((lines) => new Set([...lines, ...Object.keys(failed).map(Number)]));
            setImportError(
                Object.keys(failed).length
                    ? `Nothing was saved. Fix the ${Object.keys(failed).length === 1 ? "row" : "rows"} marked below and import again.`
                    : `Nothing was saved. ${e.message}`,
            );
            // Back to the table, so the rows can be fixed and sent again.
            setStage("preview");
        }
    };

    const isBusy = stage === "importing" || imageBusy;
    const problemRows = rows.filter((r) => r.errors.length > 0 || failures[r.line]).length;
    const tooMany = validRows.length > MAX_BATCH_ITEMS;

    return (
        <ModalOverlay isOpen={isOpen} onOpenChange={(open) => { if (!imageBusy) onOpenChange(open); }} isDismissable={!isBusy && !(isEdited && stage === "preview")}>
            <Modal className="sm:max-w-3xl">
                <Dialog>
                    <div className="flex w-full flex-col">
                        {/* Header */}
                        <div className="relative flex flex-col gap-4 px-4 pt-5 sm:px-6 sm:pt-6">
                            <FeaturedIcon icon={Upload01} color="brand" theme="light" size="lg" />
                            <div className="flex flex-col gap-0.5">
                                <AriaHeading slot="title" className="text-md font-semibold text-primary">
                                    Import items into {menu.name}
                                </AriaHeading>
                                <p className="text-sm text-tertiary">
                                    Add new items or update existing ones in bulk from a CSV file (Excel / Google Sheets → Save as CSV).
                                </p>
                            </div>
                            {!isBusy && <CloseButton onPress={() => onOpenChange(false)} className="absolute top-3 right-3" />}
                        </div>

                        <div className="flex flex-col gap-4 px-4 pt-5 sm:px-6">
                            {restaurants.length > 0 && (stage === "pick" || stage === "preview") && (
                                <div className="flex flex-col gap-2">
                                    <p className="text-sm font-medium text-secondary">Apply the rows to</p>
                                    <RestaurantScope
                                        label="Apply the rows to"
                                        allLabel="All restaurants on this menu"
                                        restaurants={restaurants}
                                        value={scope}
                                        onChange={setScope}
                                        withDefault
                                    />
                                    <p className="text-sm text-tertiary">
                                        {scopeSummary(scope, restaurants)}
                                        {singleName ? ` Changes are shown against ${singleName}'s items.` : ""}
                                    </p>
                                    {restaurantError && <InlineError message={`Could not load the chosen restaurants' items: ${restaurantError}`} />}
                                </div>
                            )}
                            {stage === "pick" && (
                                <>
                                    <MenuImageUpload multiple onBusyChange={setImageBusy} onUploaded={(name, url) => setUploadedImages((images) => ({ ...images, [name]: url }))} />
                                    <p className="text-sm text-tertiary">For local photos, upload images first, then put the exact filename (for example paneer.jpg) in the CSV image_url column. Hosted image URLs also work.</p>
                                    {Object.keys(uploadedImages).length > 0 && <p className="text-sm text-secondary">Uploaded: {Object.keys(uploadedImages).join(", ")}</p>}
                                    <FileUploadDropZone
                                        accept=".csv,text/csv"
                                        allowsMultiple={false}
                                        hint="CSV file — one row per menu item"
                                        onDropFiles={(files) => { if (!imageBusy) void readFile(files); }}
                                        onDropUnacceptedFiles={() => setFileErrors(["Please choose a .csv file."])}
                                    />
                                    {fileErrors.map((e) => (
                                        <InlineError key={e} message={fileName ? `${fileName}: ${e}` : e} />
                                    ))}

                                    <div className="flex flex-col gap-3 rounded-xl bg-secondary p-4 ring-1 ring-secondary">
                                        <div>
                                            <p className="text-sm font-semibold text-secondary">Need a file to start from?</p>
                                            <p className="text-sm text-tertiary">
                                                Choose your portion sizes and download a template, or export this menu to edit existing items.
                                            </p>
                                        </div>
                                        <TemplateBuilder items={items} menuId={menu.id} />
                                        <ul className="list-disc space-y-1 pl-5 text-sm text-tertiary">
                                            <li>
                                                Include <code className="text-secondary">name</code>, <code className="text-secondary">category</code> and a{" "}
                                                <code className="text-secondary">price:&lt;portion&gt;</code> column for each portion, such as{" "}
                                                <code className="text-secondary">price:Half</code>.
                                            </li>
                                            <li>A matching name and category updates the existing item. A new combination adds an item.</li>
                                            <li>
                                                Prices are rupees with up to 2 decimals (99.50). Leave a price cell empty if the item doesn't come in that
                                                portion.
                                            </li>
                                            <li>When updating, the row's prices replace all of the item's existing portion prices.</li>
                                        </ul>
                                    </div>
                                </>
                            )}

                            {stage !== "pick" && (
                                <>
                                    <div className="flex flex-wrap items-center gap-2">
                                        <FileDownload02 className="size-5 text-fg-quaternary" aria-hidden="true" />
                                        <span className="text-sm font-semibold text-secondary">{fileName}</span>
                                        <span className="text-sm text-tertiary">·</span>
                                        {newCount > 0 && (
                                            <Badge color="success" size="sm">
                                                {plural(newCount, "new item")}
                                            </Badge>
                                        )}
                                        {updateCount > 0 && (
                                            <Badge color="blue" size="sm">
                                                {plural(updateCount, "update")}
                                            </Badge>
                                        )}
                                        {duplicateRows > 0 && (
                                            <Badge color="warning" size="sm">
                                                {plural(duplicateRows, "duplicate")} skipped
                                            </Badge>
                                        )}
                                        {invalidRows > 0 && (
                                            <Badge color="error" size="sm">
                                                {plural(invalidRows, "row")} with errors
                                            </Badge>
                                        )}
                                        {unchangedRows > 0 && (
                                            <Badge color="gray" size="sm">
                                                {unchangedRows} unchanged
                                            </Badge>
                                        )}
                                    </div>

                                    {(stage === "finished" || (stage === "preview" && importError)) && (
                                        <div
                                            className={cx(
                                                "flex items-start gap-2 rounded-lg px-3 py-2.5 text-sm",
                                                importError ? "bg-error-primary text-error-primary" : "bg-success-primary text-success-primary",
                                            )}
                                        >
                                            {importError ? (
                                                <AlertCircle className="mt-0.5 size-4 shrink-0" />
                                            ) : (
                                                <CheckCircle className="mt-0.5 size-4 shrink-0" />
                                            )}
                                            <span>
                                                {importError ??
                                                    `Saved ${
                                                        [
                                                            summary?.created ? plural(summary.created, "new item") : "",
                                                            summary?.updated ? plural(summary.updated, "updated item") : "",
                                                        ]
                                                            .filter(Boolean)
                                                            .join(" and ") || "no new items"
                                                    }.${duplicateRows ? ` ${plural(duplicateRows, "duplicate")} skipped.` : ""}${
                                                        invalidRows
                                                            ? ` ${plural(invalidRows, "row")} with errors ${invalidRows === 1 ? "was" : "were"} skipped.`
                                                            : ""
                                                    }`}
                                            </span>
                                        </div>
                                    )}
                                    {stage === "preview" && problemRows > 0 && (
                                        <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-1">
                                            <p className="text-sm text-secondary">
                                                {plural(problemRows, "row")} {problemRows === 1 ? "needs" : "need"} fixing. You can fill in the values in the
                                                table below.
                                            </p>
                                            <Button color="link-color" size="sm" onClick={showFirstError}>
                                                Go to first error
                                            </Button>
                                        </div>
                                    )}
                                    {stage === "preview" && tooMany && (
                                        <InlineError
                                            message={`A single import can save at most ${MAX_BATCH_ITEMS} rows. Split the file and import each part.`}
                                        />
                                    )}

                                    <div className="max-h-[45vh] overflow-auto rounded-xl ring-1 ring-secondary">
                                        <table ref={tableRef} className="w-full text-left text-sm">
                                            <thead className="sticky top-0 z-10 bg-secondary text-xs font-semibold text-quaternary">
                                                <tr>
                                                    <th className="px-3 py-2">Row</th>
                                                    <th className="px-3 py-2">Action</th>
                                                    <th className="px-3 py-2">Item</th>
                                                    <th className="px-3 py-2">Prices / changes</th>
                                                </tr>
                                            </thead>
                                            <tbody className="divide-y divide-secondary">
                                                {displayRows.map((r) => {
                                                    const problems = [...r.errors, ...(failures[r.line] ?? [])];
                                                    return (
                                                        <tr
                                                            key={r.line}
                                                            data-invalid-row={problems.length > 0 || undefined}
                                                            className={cx("align-top", problems.length > 0 && "bg-error-primary/40")}
                                                        >
                                                            <td className="px-3 py-2.5 text-tertiary tabular-nums">{r.line}</td>
                                                            <td className="px-3 py-2.5">
                                                                <ActionBadge row={r} />
                                                            </td>
                                                            {stage === "preview" && editable.has(r.line) ? (
                                                                <EditableCells row={r} errors={problems} onEdit={editRow} />
                                                            ) : (
                                                                <>
                                                                    <td className="min-w-36 px-3 py-2.5">
                                                                        <p className="font-medium text-primary">{r.item.name || "—"}</p>
                                                                        <p className="text-tertiary">{r.item.category || "—"}</p>
                                                                        <Messages errors={problems} />
                                                                        {r.duplicate && <p className="text-warning-primary">{r.duplicate}</p>}
                                                                    </td>
                                                                    <td className="min-w-52 px-3 py-2.5 text-tertiary">
                                                                        {r.changes?.length ? (
                                                                            <ul className="space-y-0.5">
                                                                                {r.changes.map((c) => (
                                                                                    <ChangeLine key={`${c.isPrice}:${c.field}`} change={c} />
                                                                                ))}
                                                                            </ul>
                                                                        ) : (
                                                                            Object.entries(r.item.prices)
                                                                                .map(([label, amount]) =>
                                                                                    label === "standard"
                                                                                        ? formatRupees(amount)
                                                                                        : `${label} ${formatRupees(amount)}`,
                                                                                )
                                                                                .join(" · ") || "—"
                                                                        )}
                                                                    </td>
                                                                </>
                                                            )}
                                                        </tr>
                                                    );
                                                })}
                                            </tbody>
                                        </table>
                                    </div>
                                    {stage === "preview" && (
                                        <p className="text-sm text-tertiary">
                                            {validRows.length === 0 && problemRows === 0 ? "There is nothing to import from this file. " : ""}
                                            {unchangedRows > 0 ? "Unchanged rows are left as they are. " : ""}
                                            {invalidRows > 0 ? "Rows still showing an error are skipped. " : ""}
                                            {validRows.length > 0
                                                ? "New and updated rows are saved together: if the server rejects any of them, none are saved."
                                                : ""}
                                        </p>
                                    )}
                                </>
                            )}
                        </div>

                        {/* Footer */}
                        <div className="flex flex-col-reverse gap-3 p-4 pt-6 sm:flex-row sm:justify-end sm:px-6 sm:pt-8 sm:pb-6">
                            {stage === "preview" && (
                                <>
                                    <Button color="secondary" size="lg" onClick={() => setStage("pick")}>
                                        Choose another file
                                    </Button>
                                    <Button
                                        size="lg"
                                        iconLeading={Upload01}
                                        isDisabled={validRows.length === 0 || tooMany || isScopeEmpty(scope) || isLoadingRestaurant || !!restaurantError}
                                        onClick={() => void runImport()}
                                    >
                                        Import {plural(validRows.length, "row")}
                                    </Button>
                                </>
                            )}
                            {stage === "importing" && (
                                <Button size="lg" isLoading showTextWhileLoading>
                                    Importing {plural(validRows.length, "row")}…
                                </Button>
                            )}
                            {(stage === "finished" || stage === "pick") && (
                                <Button color={stage === "finished" ? "primary" : "secondary"} size="lg" onClick={() => onOpenChange(false)}>
                                    {stage === "finished" ? "Done" : "Cancel"}
                                </Button>
                            )}
                        </div>
                    </div>
                </Dialog>
            </Modal>
        </ModalOverlay>
    );
};

export const exportFileName = (menuName: string, restaurantName?: string) =>
    `${[slug(menuName) || "menu", restaurantName && slug(restaurantName)].filter(Boolean).join("-")}-items.csv`;
