import { useEffect, useMemo, useState } from "react";
import { AlertCircle, CheckCircle, FileDownload02, Upload01 } from "@untitledui/icons";
import { Heading as AriaHeading } from "react-aria-components";
import { FileUploadDropZone } from "@/components/application/file-upload/file-upload-base";
import { Dialog, Modal, ModalOverlay } from "@/components/application/modals/modal";
import { Badge } from "@/components/base/badges/badges";
import { Button } from "@/components/base/buttons/button";
import { CloseButton } from "@/components/base/buttons/close-button";
import { InlineError } from "@/components/feedback/error-banner";
import { FeaturedIcon } from "@/components/foundations/featured-icon/featured-icon";
import { TemplateBuilder } from "@/components/menus/template-builder";
import { ApiError, MAX_BATCH_ITEMS, type MenuItem, api } from "@/lib/api";
import { formatRupees, plural } from "@/lib/format";
import { type CsvRow, markDuplicates, parseMenuItemsCsv } from "@/lib/menu-items-csv";
import { cx } from "@/utils/cx";

interface ImportItemsModalProps {
    isOpen: boolean;
    onOpenChange: (isOpen: boolean) => void;
    menu: { id: number; name: string };
    items: MenuItem[];
    onImported: () => void;
}

type RowResult = { status: "pending" } | { status: "done" } | { status: "skipped" } | { status: "failed"; message: string };
type Stage = "pick" | "preview" | "importing" | "finished";

const slug = (s: string) => s.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "");

export const ImportItemsModal = ({ isOpen, onOpenChange, menu, items, onImported }: ImportItemsModalProps) => {
    const [stage, setStage] = useState<Stage>("pick");
    const [fileName, setFileName] = useState("");
    const [rows, setRows] = useState<CsvRow[]>([]);
    const [fileErrors, setFileErrors] = useState<string[]>([]);
    const [results, setResults] = useState<Record<number, RowResult>>({});
    const [summary, setSummary] = useState<{ created: number; updated: number }>();
    const [importError, setImportError] = useState<string>();

    useEffect(() => {
        if (isOpen) {
            setStage("pick");
            setFileName("");
            setRows([]);
            setFileErrors([]);
            setResults({});
            setSummary(undefined);
            setImportError(undefined);
        }
    }, [isOpen]);

    const itemIds = useMemo(() => new Set(items.map((i) => i.id)), [items]);
    const validRows = rows.filter((r) => r.errors.length === 0 && !r.duplicate);
    const invalidRows = rows.filter((r) => r.errors.length > 0).length;
    const duplicateRows = rows.filter((r) => r.duplicate).length;
    const newCount = validRows.filter((r) => r.id === null).length;
    const updateCount = validRows.length - newCount;

    const readFile = async (files: FileList) => {
        const file = files[0];
        if (!file) return;
        setFileName(file.name);
        const parsed = parseMenuItemsCsv(await file.text(), itemIds);
        setRows(markDuplicates(parsed.rows, items));
        setFileErrors(parsed.fileErrors);
        setStage(parsed.fileErrors.length ? "pick" : "preview");
    };

    const runImport = async () => {
        setStage("importing");
        setImportError(undefined);
        const pending: Record<number, RowResult> = {};
        for (const r of validRows) pending[r.line] = { status: "pending" };
        setResults(pending);

        // One request: the API saves every row in a single transaction, or none of them.
        try {
            const entries = validRows.map((r) => (r.id === null ? r.item : { id: r.id, ...r.item }));
            const result = await api.saveMenuItems(menu.id, entries);
            const saved: Record<number, RowResult> = {};
            for (const r of validRows) saved[r.line] = { status: "done" };
            setResults(saved);
            // Items added by someone else since this page loaded.
            const skippedLines = new Set(result.skipped.map((index) => validRows[index].line));
            if (skippedLines.size) setRows((all) => all.map((r) => (skippedLines.has(r.line) ? { ...r, duplicate: "Already on this menu" } : r)));
            setSummary({ created: result.created, updated: result.updated });
            onImported();
        } catch (err) {
            const e = err as ApiError;
            const failed: Record<number, RowResult> = {};
            for (const issue of e.issues ?? []) {
                const [, , index, ...field] = issue.loc;
                const row = typeof index === "number" ? validRows[index] : undefined;
                if (!row) continue;
                const where = field.filter((f) => typeof f === "string").join(" ");
                const message = `${where && where !== "id" ? `${where}: ` : ""}${issue.msg.replace(/^Value error, /, "")}`;
                const prev = failed[row.line];
                failed[row.line] = { status: "failed", message: prev?.status === "failed" ? `${prev.message}; ${message}` : message };
            }
            setResults(Object.fromEntries(validRows.map((r) => [r.line, failed[r.line] ?? { status: "skipped" }])));
            setImportError(
                Object.keys(failed).length
                    ? `Nothing was saved. Fix the ${Object.keys(failed).length === 1 ? "row" : "rows"} marked below and import again.`
                    : `Nothing was saved. ${e.message}`,
            );
        }
        setStage("finished");
    };

    const isBusy = stage === "importing";
    const tooMany = validRows.length > MAX_BATCH_ITEMS;

    return (
        <ModalOverlay isOpen={isOpen} onOpenChange={onOpenChange} isDismissable={!isBusy}>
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
                                <p className="text-sm text-tertiary">Add new items or update existing ones in bulk from a CSV file (Excel / Google Sheets → Save as CSV).</p>
                            </div>
                            {!isBusy && <CloseButton onPress={() => onOpenChange(false)} className="absolute top-3 right-3" />}
                        </div>

                        <div className="flex flex-col gap-4 px-4 pt-5 sm:px-6">
                            {stage === "pick" && (
                                <>
                                    <FileUploadDropZone
                                        accept=".csv,text/csv"
                                        allowsMultiple={false}
                                        hint="CSV file — one row per menu item"
                                        onDropFiles={(files) => void readFile(files)}
                                        onDropUnacceptedFiles={() => setFileErrors(["Please choose a .csv file."])}
                                    />
                                    {fileErrors.map((e) => (
                                        <InlineError key={e} message={fileName ? `${fileName}: ${e}` : e} />
                                    ))}

                                    <div className="flex flex-col gap-3 rounded-xl bg-secondary p-4 ring-1 ring-secondary">
                                        <div>
                                            <p className="text-sm font-semibold text-secondary">Need a file to start from?</p>
                                            <p className="text-sm text-tertiary">Choose your portion sizes and download a template, or export this menu to edit existing items.</p>
                                        </div>
                                        <TemplateBuilder items={items} menuId={menu.id} />
                                        <ul className="list-disc space-y-1 pl-5 text-sm text-tertiary">
                                            <li>
                                                Columns: <code className="text-secondary">id, name, category, description, image_url</code> and one{" "}
                                                <code className="text-secondary">price:&lt;portion&gt;</code> column per portion. Any name works, so add as many columns as you need (e.g. <code className="text-secondary">price:Half</code>,{" "}
                                                <code className="text-secondary">price:30 ml</code>, <code className="text-secondary">price:1 L</code>).
                                            </li>
                                            <li>
                                                Leave <code className="text-secondary">id</code> empty to add a new item; fill it in to update that item on this menu.
                                            </li>
                                            <li>A new item with the same name and category as one already on this menu is skipped, not added twice.</li>
                                            <li>Prices are rupees with up to 2 decimals (99.50). Leave a price cell empty if the item doesn't come in that portion.</li>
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
                                        {newCount > 0 && <Badge color="success" size="sm">{plural(newCount, "new item")}</Badge>}
                                        {updateCount > 0 && <Badge color="blue" size="sm">{plural(updateCount, "update")}</Badge>}
                                        {duplicateRows > 0 && <Badge color="warning" size="sm">{plural(duplicateRows, "duplicate")} skipped</Badge>}
                                        {invalidRows > 0 && <Badge color="error" size="sm">{plural(invalidRows, "row")} with errors</Badge>}
                                    </div>

                                    {stage === "finished" && (
                                        <div
                                            className={cx(
                                                "flex items-start gap-2 rounded-lg px-3 py-2.5 text-sm",
                                                importError ? "bg-error-primary text-error-primary" : "bg-success-primary text-success-primary",
                                            )}
                                        >
                                            {importError ? <AlertCircle className="mt-0.5 size-4 shrink-0" /> : <CheckCircle className="mt-0.5 size-4 shrink-0" />}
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
                                                        invalidRows ? ` ${plural(invalidRows, "row")} with errors ${invalidRows === 1 ? "was" : "were"} skipped.` : ""
                                                    }`}
                                            </span>
                                        </div>
                                    )}
                                    {stage === "preview" && tooMany && (
                                        <InlineError message={`A single import can save at most ${MAX_BATCH_ITEMS} rows. Split the file and import each part.`} />
                                    )}

                                    <div className="max-h-[45vh] overflow-auto rounded-xl ring-1 ring-secondary">
                                        <table className="w-full text-left text-sm">
                                            <thead className="sticky top-0 bg-secondary text-xs font-semibold text-quaternary">
                                                <tr>
                                                    <th className="px-3 py-2">Row</th>
                                                    <th className="px-3 py-2">Action</th>
                                                    <th className="px-3 py-2">Item</th>
                                                    <th className="px-3 py-2">Prices</th>
                                                    <th className="px-3 py-2">Status</th>
                                                </tr>
                                            </thead>
                                            <tbody className="divide-y divide-secondary">
                                                {rows.map((r) => {
                                                    const result = results[r.line];
                                                    return (
                                                        <tr key={r.line} className={cx("align-top", r.errors.length > 0 && "bg-error-primary/40")}>
                                                            <td className="px-3 py-2.5 text-tertiary tabular-nums">{r.line}</td>
                                                            <td className="px-3 py-2.5">
                                                                {r.duplicate ? <Badge color="gray" size="sm">Skip</Badge> : r.id === null ? <Badge color="success" size="sm">New</Badge> : <Badge color="blue" size="sm">Update #{r.id}</Badge>}
                                                            </td>
                                                            <td className="min-w-36 px-3 py-2.5">
                                                                <p className="font-medium text-primary">{r.item.name || "—"}</p>
                                                                <p className="text-tertiary">{r.item.category || "—"}</p>
                                                            </td>
                                                            <td className="px-3 py-2.5 text-tertiary">
                                                                {Object.entries(r.item.prices)
                                                                    .map(([label, amount]) => (label === "standard" ? formatRupees(amount) : `${label} ${formatRupees(amount)}`))
                                                                    .join(" · ") || "—"}
                                                            </td>
                                                            <td className="px-3 py-2.5">
                                                                {r.errors.length > 0 ? (
                                                                    <ul className="space-y-0.5 text-error-primary">
                                                                        {r.errors.map((e) => (
                                                                            <li key={e}>{e}</li>
                                                                        ))}
                                                                    </ul>
                                                                ) : r.duplicate ? (
                                                                    <span className="text-warning-primary">{r.duplicate}, skipped</span>
                                                                ) : result?.status === "done" ? (
                                                                    <span className="text-success-primary">✓ Saved</span>
                                                                ) : result?.status === "failed" ? (
                                                                    <span className="text-error-primary">{result.message}</span>
                                                                ) : result?.status === "skipped" ? (
                                                                    <span className="text-tertiary">Not saved</span>
                                                                ) : result?.status === "pending" ? (
                                                                    <span className="text-tertiary">Saving…</span>
                                                                ) : (
                                                                    <span className="text-tertiary">Ready</span>
                                                                )}
                                                            </td>
                                                        </tr>
                                                    );
                                                })}
                                            </tbody>
                                        </table>
                                    </div>
                                    {stage === "preview" && (
                                        <p className="text-sm text-tertiary">
                                            {duplicateRows > 0 ? "Duplicates (same name and category) won't be added again. To change an existing item, use Export CSV and keep its id. " : ""}
                                            {invalidRows > 0 ? "Rows with errors will be skipped. " : ""}The valid rows are saved together: if the server rejects any of them, none are saved.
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
                                    <Button size="lg" iconLeading={Upload01} isDisabled={validRows.length === 0 || tooMany} onClick={() => void runImport()}>
                                        Import {plural(validRows.length, "row")}
                                    </Button>
                                </>
                            )}
                            {stage === "importing" && (
                                <Button size="lg" isLoading showTextWhileLoading>
                                    Importing {plural(validRows.length, "row")}…
                                </Button>
                            )}
                            {stage === "finished" && importError && (
                                <Button color="secondary" size="lg" onClick={() => setStage("pick")}>
                                    Choose another file
                                </Button>
                            )}
                            {(stage === "finished" || stage === "pick") && (
                                <Button color={stage === "finished" ? "primary" : "secondary"} size="lg" onClick={() => onOpenChange(false)}>
                                    {stage === "finished" ? (importError ? "Close" : "Done") : "Cancel"}
                                </Button>
                            )}
                        </div>
                    </div>
                </Dialog>
            </Modal>
        </ModalOverlay>
    );
};

export const exportFileName = (menuName: string) => `${slug(menuName) || "menu"}-items.csv`;
