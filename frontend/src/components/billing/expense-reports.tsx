import { useId, useState } from "react";
import { ChevronRight, FilterLines, Plus, Receipt, XClose } from "@untitledui/icons";
import { Badge } from "@/components/base/badges/badges";
import { Button } from "@/components/base/buttons/button";
import { Input } from "@/components/base/input/input";
import { NativeSelect } from "@/components/base/select/select-native";
import { TextArea } from "@/components/base/textarea/textarea";
import { ErrorBanner, InlineError } from "@/components/feedback/error-banner";
import { FormModal } from "@/components/feedback/form-modal";
import { ApiError, api, type AccountingScope, type ExpenseReport, type ExpenseStatus, type PaymentMethod } from "@/lib/api";
import { formatRupees, localDateRange } from "@/lib/format";
import { useAsync } from "@/lib/use-async";
import { ExpensePhotoInput, ExpenseReceipt } from "./expense-photo";

const statuses = {
    in_review: { label: "In review", color: "warning" },
    approved: { label: "Approved", color: "brand" },
    rejected: { label: "Rejected", color: "error" },
    reimbursed: { label: "Reimbursed", color: "success" },
} as const;

const spendLabels = { cash: "Cash", card: "Card", upi: "UPI" } as const;

const reportTime = new Intl.DateTimeFormat(undefined, { dateStyle: "medium", timeStyle: "short" });
type LocationLabels = ReadonlyMap<number, string>;

type ExpenseFilters = { restaurant: string; status: ExpenseStatus | ""; search: string; amountFrom: string; amountTo: string; submittedBy: string; from: string; to: string };

const validAmountFilter = (value: string) => !value || /^\d+(?:\.\d{1,2})?$/.test(value);

const LogExpenseModal = ({ locationLabels, report, onClose, onSaved }: { locationLabels: LocationLabels; report?: ExpenseReport; onClose: () => void; onSaved: () => void }) => {
    const [location, setLocation] = useState(report ? String(report.restaurant_id) : locationLabels.size === 1 ? String(locationLabels.keys().next().value) : "");
    const [incurredBy, setIncurredBy] = useState(report?.incurred_by ?? "");
    const [spendMethod, setSpendMethod] = useState<PaymentMethod | "">(report?.spend_method ?? "");
    const [label, setLabel] = useState(report?.label ?? "");
    const [receiptPhoto, setReceiptPhoto] = useState<string>();
    const [photoBusy, setPhotoBusy] = useState(false);
    const [description, setDescription] = useState(report?.description ?? "");
    const [amount, setAmount] = useState(report?.amount ?? "");
    const [error, setError] = useState<string>();
    const [fieldErrors, setFieldErrors] = useState<Record<string, string>>({});
    const [isSubmitting, setIsSubmitting] = useState(false);
    const [savedReport, setSavedReport] = useState<ExpenseReport>();
    const [receiptError, setReceiptError] = useState<string>();
    const fieldsDisabled = isSubmitting || Boolean(savedReport);

    const submit = async () => {
        if (isSubmitting || photoBusy || !spendMethod) return;
        if (savedReport) { onSaved(); return; }
        setError(undefined);
        setReceiptError(undefined);
        setFieldErrors({});
        setIsSubmitting(true);
        try {
            const payload = {
                restaurant_id: Number(location), label: label.trim(), amount: amount.trim(), description: description.trim() || null,
                incurred_by: incurredBy.trim(), spend_method: spendMethod, receipt_photo: receiptPhoto,
            };
            const result = report ? await api.resubmitExpenseReport(report.id, payload) : await api.submitExpenseReport(payload);
            if (result.receipt_error) {
                setSavedReport(result);
                setReceiptError(result.receipt_error);
            } else onSaved();
        } catch (err) {
            if (err instanceof ApiError && Object.keys(err.fieldErrors).length) setFieldErrors(err.fieldErrors);
            else setError(err instanceof Error ? err.message : "Could not submit the expense.");
        } finally {
            setIsSubmitting(false);
        }
    };

    return (
        <FormModal
            isOpen
            onOpenChange={(open) => { if (!open && !isSubmitting && !photoBusy) { if (savedReport) onSaved(); else onClose(); } }}
            icon={Receipt}
            title={report ? "Edit expense" : "Log expense"}
            submitLabel={savedReport ? "Done" : report ? report.status === "rejected" ? "Resubmit for review" : "Save changes" : "Submit for review"}
            dismissLabel={savedReport ? "Close" : "Cancel"}
            isSubmitting={isSubmitting || photoBusy}
            isSubmitDisabled={!location || !label.trim() || !amount.trim() || !incurredBy.trim() || !spendMethod}
            error={error}
            onSubmit={submit}
        >
            <NativeSelect
                label="Restaurant"
                value={location}
                options={[{ value: "", label: "Choose a restaurant" }, ...Array.from(locationLabels, ([id, name]) => ({ value: String(id), label: name }))]}
                onChange={(event) => setLocation(event.currentTarget.value)}
                disabled={fieldsDisabled}
                required
                aria-invalid={Boolean(fieldErrors.restaurant_id)}
                hint={fieldErrors.restaurant_id}
            />
            {report?.rejection_reason && <p className="text-sm text-secondary">Rejection reason: {report.rejection_reason}</p>}
            <Input label="Person who incurred the expense" value={incurredBy} onChange={setIncurredBy} maxLength={200} isRequired
                isDisabled={fieldsDisabled} isInvalid={Boolean(fieldErrors.incurred_by)} hint={fieldErrors.incurred_by} />
            <Input
                label="Expense label" value={label} onChange={setLabel} maxLength={200} isRequired
                isDisabled={fieldsDisabled} isInvalid={Boolean(fieldErrors.label)} hint={fieldErrors.label}
            />
            <Input
                label="Amount (₹)" value={amount} onChange={setAmount} inputMode="decimal" isRequired
                isDisabled={fieldsDisabled} isInvalid={Boolean(fieldErrors.amount)} hint={fieldErrors.amount}
            />
            <NativeSelect
                label="Spend method"
                value={spendMethod}
                options={[{ value: "", label: "Choose a spend method" }, ...Object.entries(spendLabels).map(([value, label]) => ({ value, label }))]}
                onChange={(event) => setSpendMethod(event.currentTarget.value as PaymentMethod | "")}
                disabled={fieldsDisabled}
                required
                aria-invalid={Boolean(fieldErrors.spend_method)}
                hint={fieldErrors.spend_method}
            />
            {savedReport && <p role="status" className="text-sm text-secondary">Expense saved. You can retry the receipt upload here or attach a photo from the expense later.</p>}
            <ExpensePhotoInput value={receiptPhoto} onChange={(value) => { setReceiptPhoto(value); setReceiptError(undefined); }} disabled={isSubmitting} onBusyChange={setPhotoBusy}
                uploadError={receiptError ?? fieldErrors.receipt_photo} />
            {savedReport && <Button type="button" size="sm" color="secondary" isDisabled={!receiptPhoto || isSubmitting || photoBusy} onClick={async () => {
                if (!receiptPhoto) return;
                setIsSubmitting(true); setReceiptError(undefined);
                try { await api.uploadExpenseReceipt(savedReport.id, receiptPhoto); onSaved(); }
                catch (err) { setReceiptError(err instanceof Error ? err.message : "Could not upload receipt. Please retry."); }
                finally { setIsSubmitting(false); }
            }}>Retry receipt upload</Button>}
            {(savedReport ?? report)?.has_receipt && <p className="text-sm text-tertiary">Existing receipt is kept until a replacement uploads successfully.</p>}
            <TextArea
                label="Description (optional)" value={description} onChange={setDescription} rows={3} maxLength={1000}
                isDisabled={fieldsDisabled} isInvalid={Boolean(fieldErrors.description)} hint={fieldErrors.description}
            />
        </FormModal>
    );
};

type ExpenseDecision = { report: ExpenseReport; status: Exclude<ExpenseStatus, "in_review"> };

const decisionLabels = {
    approved: "Approve expense",
    rejected: "Reject expense",
    reimbursed: "Mark reimbursed",
} as const;

const ExpenseStatusModal = ({ report, status, onClose, onSaved }: ExpenseDecision & { onClose: () => void; onSaved: () => void }) => {
    const [error, setError] = useState<string>();
    const [reason, setReason] = useState("");
    const [isSubmitting, setIsSubmitting] = useState(false);
    const action = status === "approved" && report.spend_method === "cash" ? "Approve and mark reimbursed" : decisionLabels[status];

    const submit = async () => {
        if (isSubmitting) return;
        setError(undefined);
        setIsSubmitting(true);
        try {
            await api.changeExpenseStatus(report.id, status, status === "rejected" ? reason.trim() || undefined : undefined);
            onSaved();
        } catch (err) {
            setError(err instanceof ApiError ? err.fieldErrors.rejection_reason ?? err.message :
                err instanceof Error ? err.message : "Could not update the expense.");
        } finally {
            setIsSubmitting(false);
        }
    };

    return (
        <FormModal
            isOpen
            onOpenChange={(open) => { if (!open && !isSubmitting) onClose(); }}
            icon={Receipt}
            title={action}
            submitLabel={action}
            isSubmitting={isSubmitting}
            error={error}
            onSubmit={submit}
        >
            <p className="break-words text-sm text-secondary">{report.label} · {formatRupees(report.amount)} · {report.incurred_by ?? report.submitted_by}</p>
            {status === "rejected" && (
                <TextArea label="Rejection reason (optional)" value={reason} onChange={setReason} rows={3} maxLength={1000} isDisabled={isSubmitting} />
            )}
            {status === "approved" && <p className="text-sm text-secondary">{report.spend_method === "cash"
                ? "Approving this Cash expense immediately marks it Reimbursed and counts it as Cash outflow."
                : "This expense will stay Approved until reimbursement is recorded later."}</p>}
            {status === "reimbursed" && <p className="text-sm text-secondary">Confirm after the submitter has received the reimbursement.</p>}
        </FormModal>
    );
};

export const ExpenseReports = ({
    locationLabels,
    scope = {},
    isAdmin = false,
    fixedStatus,
    title = "Expense reports",
    isExpanded = true,
    onChange,
    onToggle,
}: {
    locationLabels: LocationLabels;
    scope?: AccountingScope;
    isAdmin?: boolean;
    fixedStatus?: ExpenseStatus;
    title?: string;
    isExpanded?: boolean;
    onChange?: () => void;
    onToggle?: () => void;
}) => {
    const { restaurantId, from: scopeFrom, before: scopeBefore } = scope;
    const [page, setPage] = useState(1);
    const [filters, setFilters] = useState<ExpenseFilters>({ restaurant: "", status: "", search: "", amountFrom: "", amountTo: "", submittedBy: "", from: "", to: "" });
    const [draft, setDraft] = useState<ExpenseFilters>();
    const [filterError, setFilterError] = useState<string>();
    const { data: users } = useAsync(() => isAdmin ? api.listUsers() : Promise.resolve([]), [isAdmin]);
    const range = localDateRange(filters.from, filters.to);
    const fixedRange = Boolean(scopeFrom || scopeBefore);
    const effectiveRange = fixedRange ? { start: scopeFrom, before: scopeBefore, error: undefined } : range;
    const effectiveRestaurant = restaurantId ?? (filters.restaurant ? Number(filters.restaurant) : undefined);
    const status = fixedStatus ?? filters.status;
    const loadExpenses = () => api.listExpenseReports(
        { restaurantId: effectiveRestaurant, from: effectiveRange.start, before: effectiveRange.before }, page,
        { status: status || undefined, search: filters.search.trim() || undefined, amountFrom: filters.amountFrom || undefined, amountTo: filters.amountTo || undefined, submittedByUserId: filters.submittedBy ? Number(filters.submittedBy) : undefined },
    );
    const { data, error, isLoading, reload } = useAsync(loadExpenses, [effectiveRestaurant, effectiveRange.start, effectiveRange.before, page, status, filters.search, filters.amountFrom, filters.amountTo, filters.submittedBy]);
    const reports = data?.reports;
    const historyValue = (field: string, value: string | null) =>
        value === null ? "—" : field === "restaurant_id" ? locationLabels.get(Number(value)) ?? "Unavailable restaurant" : field === "spend_method" ? spendLabels[value as PaymentMethod] ?? value : value;
    const [isLogging, setIsLogging] = useState(false);
    const [editing, setEditing] = useState<ExpenseReport>();
    const [selected, setSelected] = useState<ExpenseDecision>();
    const listId = useId();

    const onSaved = (submitted = false) => {
        setIsLogging(false);
        setEditing(undefined);
        setSelected(undefined);
        if (submitted && page > 1) setPage(1);
        else void reload();
        onChange?.();
    };

    return (
        <section aria-label="Expense reports" className="flex flex-col gap-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
                {isAdmin && (
                    <div className="flex flex-wrap items-center gap-2">
                        <h2 className="text-md font-semibold text-primary">
                            <button
                                type="button"
                                className="group inline-flex min-h-9 cursor-pointer items-center gap-2 rounded outline-brand hover:text-brand-secondary focus-visible:outline-2"
                                aria-expanded={isExpanded}
                                aria-controls={listId}
                                onClick={onToggle}
                            >
                                <ChevronRight className="size-5 text-fg-quaternary group-aria-expanded:rotate-90" aria-hidden="true" />
                                {title}
                            </button>
                        </h2>
                    </div>
                )}
                <div className="flex flex-wrap gap-2">
                    {!fixedStatus && <Button size="sm" color="secondary" iconLeading={FilterLines} aria-haspopup="dialog" onClick={() => setDraft({ ...filters, restaurant: filters.restaurant || restaurantId?.toString() || "", from: filters.from || scopeFrom?.slice(0, 10) || "", to: filters.to || (scopeBefore ? new Date(new Date(scopeBefore).getTime() - 86400000).toISOString().slice(0, 10) : "") })}>Filters</Button>}
                    <Button size="sm" iconLeading={Plus} isDisabled={!locationLabels.size} aria-haspopup="dialog" onClick={() => setIsLogging(true)}>Log expense</Button>
                </div>
            </div>
            {(filters.restaurant || status || filters.search || filters.amountFrom || filters.amountTo || filters.submittedBy || filters.from || filters.to) && !fixedStatus && (
                <div className="flex flex-wrap items-center gap-2 text-sm text-secondary" aria-label="Applied expense filters">
                    {effectiveRestaurant && <span className="rounded-full border border-secondary px-3 py-1">{locationLabels.get(effectiveRestaurant) ?? "Location"}</span>}
                    {status && <span className="rounded-full border border-secondary px-3 py-1">{statuses[status].label}</span>}
                    {filters.search && <span className="rounded-full border border-secondary px-3 py-1">Text: {filters.search}</span>}
                    {filters.submittedBy && <span className="rounded-full border border-secondary px-3 py-1">Submitted by: {users?.find((user) => String(user.id) === filters.submittedBy)?.name ?? "Staff"}</span>}
                    {(filters.amountFrom || filters.amountTo) && <span className="rounded-full border border-secondary px-3 py-1">Amount: {filters.amountFrom || "0"}–{filters.amountTo || "any"}</span>}
                    {(filters.from || filters.to) && <span className="rounded-full border border-secondary px-3 py-1">Date: {filters.from || "Any"} – {filters.to || "Any"}</span>}
                    <button type="button" className="inline-flex size-8 items-center justify-center rounded-full outline-brand hover:bg-primary_hover focus-visible:outline-2" aria-label="Clear expense filters" onClick={() => { setFilters({ restaurant: "", status: "", search: "", amountFrom: "", amountTo: "", submittedBy: "", from: "", to: "" }); setPage(1); }}><XClose className="size-4" aria-hidden="true" /></button>
                </div>
            )}
            {effectiveRange.error && <InlineError message={effectiveRange.error} />}
            {draft && (
                <FormModal isOpen onOpenChange={(open) => !open && setDraft(undefined)} icon={FilterLines} title="Filter expense reports" submitLabel="Apply filters" isSubmitDisabled={Boolean(localDateRange(draft.from, draft.to).error) || !validAmountFilter(draft.amountFrom) || !validAmountFilter(draft.amountTo) || Boolean(draft.amountFrom && draft.amountTo && Number(draft.amountFrom) > Number(draft.amountTo))} error={filterError} onSubmit={() => {
                    const rangeError = localDateRange(draft.from, draft.to).error;
                    if (rangeError) { setFilterError(rangeError); return; }
                    setFilterError(undefined); setFilters(draft); setDraft(undefined); setPage(1); if (!isExpanded) onToggle?.();
                }}>
                    <NativeSelect label="Restaurant location" value={draft.restaurant} disabled={restaurantId !== undefined} options={[{ value: "", label: "All locations" }, ...Array.from(locationLabels, ([id, label]) => ({ value: String(id), label }))]} onChange={(event) => setDraft({ ...draft, restaurant: event.currentTarget.value })} />
                    <NativeSelect label="Status" value={draft.status} disabled={Boolean(fixedStatus)} options={[{ value: "", label: "All statuses" }, ...Object.entries(statuses).map(([value, { label }]) => ({ value, label }))]} onChange={(event) => setDraft({ ...draft, status: event.currentTarget.value as ExpenseStatus | "" })} />
                    {isAdmin && <NativeSelect label="Submitted by" value={draft.submittedBy} options={[{ value: "", label: "All staff" }, ...(users ?? []).map((user) => ({ value: String(user.id), label: user.name }))]} onChange={(event) => setDraft({ ...draft, submittedBy: event.currentTarget.value })} />}
                    <Input label="Search label or description" value={draft.search} onChange={(value) => setDraft({ ...draft, search: value })} maxLength={200} />
                    <div className="grid grid-cols-1 gap-4 sm:grid-cols-2"><Input label="Amount from (₹)" value={draft.amountFrom} onChange={(value) => setDraft({ ...draft, amountFrom: value })} inputMode="decimal" /><Input label="Amount to (₹)" value={draft.amountTo} onChange={(value) => setDraft({ ...draft, amountTo: value })} inputMode="decimal" /></div>
                    <div className="grid grid-cols-1 gap-4 sm:grid-cols-2"><Input label="Report date from" type="date" value={draft.from} isDisabled={fixedRange} onChange={(value) => setDraft({ ...draft, from: value })} /><Input label="Report date to" type="date" value={draft.to} isDisabled={fixedRange} onChange={(value) => setDraft({ ...draft, to: value })} /></div>
                </FormModal>
            )}
            <div id={listId} hidden={!isExpanded}>
                {error ? (
                    <ErrorBanner error={error} onRetry={reload} />
                ) : isLoading || !reports?.length ? (
                    <p role="status" className="rounded-xl bg-primary p-4 text-sm text-tertiary ring-1 ring-secondary">
                        {isLoading || !reports
                            ? "Loading expense reports…"
                            : page > 1 ? "No expense reports on this page." : "No expense reports match this view."}
                    </p>
                ) : (
                    <ul className="divide-y divide-secondary rounded-xl bg-primary shadow-xs ring-1 ring-secondary">
                        {reports.map((report) => (
                            <li key={report.id}>
                                <details className="group">
                                    <summary className="flex cursor-pointer list-none flex-wrap items-center gap-x-4 gap-y-2 rounded-xl p-4 outline-brand focus-visible:outline-2 [&::-webkit-details-marker]:hidden">
                                        <span className="min-w-36 flex-1">
                                            <span className="block break-words font-semibold text-primary">{report.label}</span>
                                            <span className="block break-words text-sm text-tertiary">
                                                {locationLabels.get(report.restaurant_id) ?? `Restaurant #${report.restaurant_id}`} · {report.incurred_by ?? report.submitted_by}
                                            </span>
                                        </span>
                                        <span className="text-sm font-semibold text-primary tabular-nums">{formatRupees(report.amount)} · {spendLabels[report.spend_method]}</span>
                                        <Badge size="sm" color={statuses[report.status].color}>{statuses[report.status].label}</Badge>
                                        <ChevronRight className="size-4 text-fg-quaternary group-open:rotate-90" aria-hidden="true" />
                                    </summary>
                                    <p className="px-4 pb-3 text-sm text-secondary">Spend method: {spendLabels[report.spend_method]}</p>
                                    {(report.description || report.rejection_reason) && (
                                        <dl className="space-y-2 px-4 pb-4 text-sm">
                                            {report.description && (
                                                <div>
                                                    <dt className="font-medium text-secondary">Description</dt>
                                                    <dd className="break-words whitespace-pre-wrap text-tertiary">{report.description}</dd>
                                                </div>
                                            )}
                                            {report.rejection_reason && (
                                                <div>
                                                    <dt className="font-medium text-secondary">Rejection reason</dt>
                                                    <dd className="break-words whitespace-pre-wrap text-tertiary">{report.rejection_reason}</dd>
                                                </div>
                                            )}
                                        </dl>
                                    )}
                                    {!!report.history?.length && <details className="px-4 pb-4 text-sm text-secondary">
                                        <summary className="cursor-pointer font-medium">Edit history ({report.history.length})</summary>
                                        <ol className="mt-2 space-y-3">{report.history.map((edit) => <li key={edit.id}>
                                            <p>{edit.actor_name} · {reportTime.format(new Date(edit.edited_at))}</p>
                                            {edit.receipt_action && <p>Receipt {edit.receipt_action}</p>}
                                            {Object.entries(edit.changes).map(([field, [before, after]]) => <p key={field} className="break-words">{field === "restaurant_id" ? "Restaurant" : field.replaceAll("_", " ")}: {historyValue(field, before)} → {historyValue(field, after)}</p>)}
                                        </li>)}</ol>
                                    </details>}
                                    <ExpenseReceipt id={report.id} hasReceipt={report.has_receipt} onChanged={() => { void reload(); onChange?.(); }} />
                                    <div className="flex flex-wrap items-end justify-between gap-3 px-4 pb-4">
                                        <dl className="grid gap-x-4 gap-y-1 text-sm sm:grid-cols-[auto_1fr]">
                                            {([
                                                ["Submitted", report.submitted_by, report.submitted_at],
                                                ["Approved", report.approved_by, report.approved_at],
                                                ["Rejected", report.rejected_by, report.rejected_at],
                                                ["Reimbursed", report.reimbursed_by, report.reimbursed_at],
                                            ] as const).map(([label, actor, at]) => at && (
                                                <div key={label} className="contents">
                                                    <dt className="font-medium text-secondary">{label}</dt>
                                                    <dd className="mb-1 text-tertiary sm:mb-0">{actor} · <time dateTime={at}>{reportTime.format(new Date(at))}</time></dd>
                                                </div>
                                            ))}
                                        </dl>
                                        {isAdmin && report.status === "in_review" && (
                                            <div className="flex flex-wrap gap-2">
                                                <Button size="sm" color="secondary" aria-haspopup="dialog" onClick={() => setSelected({ report, status: "approved" })}>
                                                    Approve
                                                </Button>
                                                <Button size="sm" color="secondary" aria-haspopup="dialog" onClick={() => setSelected({ report, status: "rejected" })}>
                                                    Reject
                                                </Button>
                                            </div>
                                        )}
                                        {isAdmin && report.status === "approved" && (
                                            <Button size="sm" color="secondary" aria-haspopup="dialog" onClick={() => setSelected({ report, status: "reimbursed" })}>
                                                Mark reimbursed
                                            </Button>
                                        )}
                                        {["rejected", "in_review"].includes(report.status) && (
                                            <Button size="sm" color="secondary" aria-haspopup="dialog" isDisabled={!locationLabels.size} onClick={() => setEditing(report)}>
                                                {report.status === "rejected" ? "Edit and resubmit" : "Edit expense"}
                                            </Button>
                                        )}
                                    </div>
                                </details>
                            </li>
                        ))}
                    </ul>
                )}
                {(page > 1 || data?.has_more) && (
                    <nav className="mt-3 flex flex-wrap items-center justify-between gap-2" aria-label="Expense report pages">
                        <Button color="secondary" size="sm" isDisabled={isLoading || page === 1} onClick={() => setPage(page - 1)}>
                            Newer expenses
                        </Button>
                        <span className="text-sm text-tertiary" aria-live="polite">Page {page}</span>
                        <Button color="secondary" size="sm" isDisabled={isLoading || !!error || !data?.has_more} onClick={() => setPage(page + 1)}>
                            Older expenses
                        </Button>
                    </nav>
                )}
            </div>
            {editing && <LogExpenseModal key={editing.id} report={editing} locationLabels={locationLabels} onClose={() => setEditing(undefined)} onSaved={() => onSaved(true)} />}
            {isLogging && <LogExpenseModal locationLabels={locationLabels} onClose={() => setIsLogging(false)} onSaved={() => onSaved(true)} />}
            {selected && <ExpenseStatusModal {...selected} onClose={() => setSelected(undefined)} onSaved={onSaved} />}
        </section>
    );
};
