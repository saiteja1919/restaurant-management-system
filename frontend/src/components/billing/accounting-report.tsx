import { useState } from "react";
import { FilterLines, XClose } from "@untitledui/icons";
import { Link, useSearchParams } from "react-router";
import { Badge } from "@/components/base/badges/badges";
import { Button } from "@/components/base/buttons/button";
import { Input } from "@/components/base/input/input";
import { NativeSelect } from "@/components/base/select/select-native";
import { AccountingCashFlow } from "@/components/billing/accounting-cash-flow";
import { CheckoutDetails } from "@/components/billing/checkout-details";
import { ExpenseReports } from "@/components/billing/expense-reports";
import { UpiReference } from "@/components/billing/upi-reference";
import { ErrorBanner, InlineError } from "@/components/feedback/error-banner";
import { FormModal } from "@/components/feedback/form-modal";
import { api, type AccountingEntry, type PaymentMethod } from "@/lib/api";
import { formatRupees } from "@/lib/format";
import { orderEditorPath } from "@/lib/order-links";
import { useAsync } from "@/lib/use-async";

const methods = [
    { value: "card", label: "Card" },
    { value: "upi", label: "UPI" },
    { value: "cash", label: "Cash" },
] as const;

const recordTypes = [
    { value: "invoices", label: "Invoices" },
    { value: "expenses", label: "Expenses" },
] as const;

const dateBoundary = (value: string, followingDay = false) => {
    if (!/^\d{4}-\d{2}-\d{2}$/.test(value)) return undefined;
    const date = new Date(`${value}T00:00:00`);
    if (date.getDate() !== Number(value.slice(8))) return undefined;
    if (followingDay) {
        date.setDate(date.getDate() + 1);
        date.setHours(0, 0, 0, 0);
    }
    const iso = date.toISOString();
    return iso.length === 24 && !iso.startsWith("0000") ? iso : undefined;
};

const dateRange = (from: string, to: string) => {
    const start = dateBoundary(from);
    const before = dateBoundary(to, true);
    let error: string | undefined;
    if ((from && !start) || (to && !before)) error = "Enter valid dates.";
    else if (from && to && from > to) error = "The end date must be on or after the start date.";
    return { start, before, error };
};

const dateFormat = new Intl.DateTimeFormat(undefined, { dateStyle: "medium", timeZone: "UTC" });
const formatDateFilter = (value: string) => {
    const day = new Date(`${value}T00:00:00Z`);
    return Number.isNaN(day.getTime()) ? value : dateFormat.format(day);
};

const dateFilterLabel = (from: string, to: string) => {
    if (!from) return `Through ${formatDateFilter(to)}`;
    if (!to) return `From ${formatDateFilter(from)}`;
    return from === to ? formatDateFilter(from) : `${formatDateFilter(from)} – ${formatDateFilter(to)}`;
};

type ReportFilters = Record<"restaurant" | "method" | "from" | "to" | "record", string>;

const FilterChip = ({ name, value, clear }: { name: string; value: string; clear: () => void }) => (
    <li className="inline-flex min-w-0 max-w-full items-center gap-1 rounded-full border border-secondary bg-primary py-0.5 pr-0.5 pl-3 text-sm text-secondary">
        <span className="break-words [overflow-wrap:anywhere]">{value}</span>
        <button
            type="button"
            aria-label={`Remove ${name} filter`}
            className="inline-flex size-7 shrink-0 cursor-pointer items-center justify-center rounded-full text-fg-quaternary outline-brand hover:bg-primary_hover hover:text-fg-secondary focus-visible:outline-2"
            onClick={clear}
        >
            <XClose className="size-3.5" aria-hidden="true" />
        </button>
    </li>
);

type PaymentPortion = AccountingEntry & { method: PaymentMethod; amount: string };

const groupInvoices = (entries: AccountingEntry[]) => {
    const invoices = new Map<number, { bill: AccountingEntry; payments: PaymentPortion[] }>();
    for (const entry of entries) {
        let invoice = invoices.get(entry.id);
        if (!invoice) {
            invoice = { bill: entry, payments: [] };
            invoices.set(entry.id, invoice);
        }
        if (entry.method !== null && entry.amount !== null) {
            invoice.payments.push({ ...entry, method: entry.method, amount: entry.amount });
        }
    }
    return Array.from(invoices.values());
};

export const AccountingReport = ({ restaurantId, locationLabels }: { restaurantId?: number; locationLabels: ReadonlyMap<number, string> }) => {
    const [params, setParams] = useSearchParams();
    const [draft, setDraft] = useState<ReportFilters>();
    const [expensesExpanded, setExpensesExpanded] = useState(true);
    const recordType = recordTypes.find(({ value }) => value === params.get("record"));
    const showInvoices = recordType?.value !== "expenses";
    const showExpenses = recordType?.value !== "invoices";
    const selectedMethod = showInvoices ? methods.find(({ value }) => value === params.get("method")) : undefined;
    const method = selectedMethod?.value;
    const from = params.get("from") ?? "";
    const to = params.get("to") ?? "";
    const { start, before, error: dateError } = dateRange(from, to);
    const draftError = draft && dateRange(draft.from, draft.to).error;
    const locationLabel = restaurantId === undefined ? undefined : locationLabels.get(restaurantId);
    const requestedPage = Number(params.get("page"));
    const page = Number.isSafeInteger(requestedPage) && requestedPage > 0 ? requestedPage : 1;
    const scope = { restaurantId, from: start, before };
    const loadCashFlow = async () => dateError ? undefined : api.getAccountingSummary(scope, method);
    const cashFlow = useAsync(loadCashFlow, [restaurantId, start, before, method, dateError]);
    const loadInvoices = async () => dateError || !showInvoices ? undefined : api.listAccounting(restaurantId, method, page, scope);
    const { data, isLoading, error, reload } = useAsync(loadInvoices, [restaurantId, method, page, start, before, dateError, showInvoices]);
    const invoices = groupInvoices(data?.entries ?? []);

    const changeFilters = (values: Partial<ReportFilters>, nextPage = 1) => {
        const next = new URLSearchParams(params);
        for (const [name, value] of Object.entries(values)) {
            if (value) next.set(name, value);
            else next.delete(name);
        }
        if (nextPage > 1) next.set("page", String(nextPage));
        else next.delete("page");
        setParams(next);
    };

    const changeDraft = (key: keyof ReportFilters, value: string) => {
        setDraft((current) => current && { ...current, [key]: value });
    };

    return (
        <section aria-label="Accounting records" className="flex flex-col gap-4">
            <div className="flex flex-wrap items-center gap-2">
                <Button
                    size="sm" color="secondary" iconLeading={FilterLines} aria-haspopup="dialog"
                    onClick={() => setDraft({ restaurant: restaurantId?.toString() ?? "", method: method ?? "", from, to, record: recordType?.value ?? "" })}
                >
                    Filters
                </Button>
                {(locationLabel || selectedMethod || from || to || recordType) && (
                    <ul aria-label="Applied filters" className="flex max-w-full flex-wrap items-center gap-2">
                        {locationLabel && <FilterChip name="location" value={locationLabel} clear={() => changeFilters({ restaurant: "" })} />}
                        {selectedMethod && <FilterChip name="payment method" value={selectedMethod.label} clear={() => changeFilters({ method: "" })} />}
                        {(from || to) && <FilterChip name="date" value={dateFilterLabel(from, to)} clear={() => changeFilters({ from: "", to: "" })} />}
                        {recordType && <FilterChip name="record type" value={recordType.label} clear={() => changeFilters({ record: "" })} />}
                    </ul>
                )}
            </div>
            {draft && (
                <FormModal
                    isOpen
                    onOpenChange={(open) => !open && setDraft(undefined)}
                    icon={FilterLines}
                    title="Filter Accounting records"
                    submitLabel="Apply filters"
                    isSubmitDisabled={Boolean(draftError)}
                    error={draftError}
                    onSubmit={() => {
                        if (draftError) return;
                        changeFilters({ ...draft, method: draft.record === "expenses" ? "" : draft.method });
                        setDraft(undefined);
                    }}
                >
                    <NativeSelect
                        label="Restaurant location"
                        value={draft.restaurant}
                        options={[{ label: "All locations", value: "" }, ...Array.from(locationLabels, ([id, label]) => ({ label, value: String(id) }))]}
                        onChange={(event) => changeDraft("restaurant", event.currentTarget.value)}
                    />
                    <NativeSelect
                        label="Record type"
                        value={draft.record}
                        options={[{ label: "Invoices and expenses", value: "" }, ...recordTypes]}
                        hint="Choose which records to include in the list."
                        onChange={(event) => changeDraft("record", event.currentTarget.value)}
                    />
                    <NativeSelect
                        label="Payment method"
                        value={draft.method}
                        options={[{ label: "All payment methods", value: "" }, ...methods]}
                        hint="Filters invoice inflow and the invoice list."
                        disabled={draft.record === "expenses"}
                        onChange={(event) => changeDraft("method", event.currentTarget.value)}
                    />
                    <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
                        <Input label="Date from" type="date" value={draft.from} onChange={(value) => changeDraft("from", value)} />
                        <Input label="Date to" type="date" value={draft.to} onChange={(value) => changeDraft("to", value)} />
                    </div>
                    <p className="text-sm text-tertiary">Dates use invoice checkout and expense reimbursement. Expenses awaiting reimbursement use their submission date.</p>
                </FormModal>
            )}
            {dateError ? (
                <InlineError message={dateError} />
            ) : (
                <>
                    {cashFlow.error ? (
                        <ErrorBanner error={cashFlow.error} onRetry={cashFlow.reload} />
                    ) : <AccountingCashFlow data={cashFlow.isLoading ? undefined : cashFlow.data} />}
                    {showExpenses && (
                        <ExpenseReports
                            key={[restaurantId, start, before].join("/")}
                            locationLabels={locationLabels}
                            scope={scope}
                            onChange={cashFlow.reload}
                            isExpanded={expensesExpanded}
                            onToggle={() => setExpensesExpanded((expanded) => !expanded)}
                            isAdmin
                        />
                    )}
                </>
            )}
            {dateError || !showInvoices ? null : error ? <ErrorBanner error={error} onRetry={reload} /> : isLoading || !data ? (
                <p role="status" className="text-sm text-tertiary">Loading bills…</p>
            ) : (
                <>
                    <h2 className="text-md font-semibold text-primary">Invoices</h2>
                    {invoices.length ? (
                        <ul className="divide-y divide-secondary rounded-xl bg-primary shadow-xs ring-1 ring-secondary">
                            {invoices.map(({ bill, payments }) => (
                                <li key={bill.id} className="flex flex-wrap items-start justify-between gap-3 p-4 sm:px-5">
                                    <div className="min-w-0">
                                        <Link
                                            to={orderEditorPath(bill)}
                                            state={{ ordersHref: `/orders${params.size ? `?${params}` : ""}` }}
                                            className="rounded font-semibold text-primary underline-offset-4 outline-focus-ring hover:underline focus-visible:outline-2"
                                        >
                                            Invoice #{bill.invoice_number}
                                        </Link>
                                        <p className="break-words text-sm text-secondary">
                                            {locationLabels.get(bill.restaurant_id) ?? `Location #${bill.restaurant_id}`}
                                            {bill.type === "dine_in" ? ` · Table ${bill.table_number}` : " · Takeaway"}
                                        </p>
                                        {bill.customer_name && <p className="break-words text-sm text-tertiary">{bill.customer_name}</p>}
                                        <CheckoutDetails checkout={bill} />
                                    </div>
                                    <div className="flex min-w-0 max-w-full flex-col items-start gap-1 sm:items-end">
                                        {payments.length ? (
                                            <>
                                                <p className="text-sm font-semibold text-primary">{formatRupees(bill.amount_due)} paid</p>
                                                <ul aria-label="Payment breakdown" className="flex flex-wrap gap-x-3 gap-y-1 text-sm text-secondary">
                                                    {payments.map(({ method, amount }) => (
                                                        <li key={method}>{methods.find(({ value }) => value === method)?.label} {formatRupees(amount)}</li>
                                                    ))}
                                                </ul>
                                                {payments.filter((payment) => payment.method === "upi").map((payment) => (
                                                    <UpiReference
                                                        key={payment.method} orderId={bill.id} invoiceNumber={bill.invoice_number}
                                                        reference={payment.upi_reference} review={payment.upi_reference_request} onChange={reload}
                                                    />
                                                ))}
                                            </>
                                        ) : (
                                            <>
                                                <Badge size="sm" color={bill.amount_due === "0.00" ? "success" : "warning"}>
                                                    {bill.amount_due === "0.00" ? "Settled" : "Awaiting payment"}
                                                </Badge>
                                                <p className="text-sm text-tertiary">{formatRupees(bill.amount_due)} due</p>
                                            </>
                                        )}
                                    </div>
                                </li>
                            ))}
                        </ul>
                    ) : <p className="rounded-xl bg-primary p-8 text-center text-sm text-tertiary ring-1 ring-secondary">No bills match these filters.</p>}
                    {(page > 1 || data.has_more) && (
                        <div className="flex justify-between gap-2">
                            <Button color="secondary" size="sm" isDisabled={page === 1} onClick={() => changeFilters({}, page - 1)}>Newer bills</Button>
                            <span className="text-sm text-tertiary">Page {page}</span>
                            <Button color="secondary" size="sm" isDisabled={!data.has_more} onClick={() => changeFilters({}, page + 1)}>Older bills</Button>
                        </div>
                    )}
                </>
            )}
        </section>
    );
};
