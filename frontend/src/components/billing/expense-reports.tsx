import { useId, useState } from "react";
import { ChevronRight, Plus, Receipt } from "@untitledui/icons";
import { Badge } from "@/components/base/badges/badges";
import { Button } from "@/components/base/buttons/button";
import { Input } from "@/components/base/input/input";
import { NativeSelect } from "@/components/base/select/select-native";
import { TextArea } from "@/components/base/textarea/textarea";
import { ErrorBanner } from "@/components/feedback/error-banner";
import { FormModal } from "@/components/feedback/form-modal";
import { ApiError, api, type AccountingScope, type ExpenseReport, type ExpenseStatus } from "@/lib/api";
import { formatRupees } from "@/lib/format";
import { useAsync } from "@/lib/use-async";

const statuses = {
    in_review: { label: "In review", color: "warning" },
    approved: { label: "Approved", color: "brand" },
    rejected: { label: "Rejected", color: "error" },
    reimbursed: { label: "Reimbursed", color: "success" },
} as const;

const reportTime = new Intl.DateTimeFormat(undefined, { dateStyle: "medium", timeStyle: "short" });
type LocationLabels = ReadonlyMap<number, string>;

const LogExpenseModal = ({ locationLabels, onClose, onSaved }: { locationLabels: LocationLabels; onClose: () => void; onSaved: () => void }) => {
    const [location, setLocation] = useState(locationLabels.size === 1 ? String(locationLabels.keys().next().value) : "");
    const [label, setLabel] = useState("");
    const [description, setDescription] = useState("");
    const [amount, setAmount] = useState("");
    const [error, setError] = useState<string>();
    const [fieldErrors, setFieldErrors] = useState<Record<string, string>>({});
    const [isSubmitting, setIsSubmitting] = useState(false);

    const submit = async () => {
        if (isSubmitting) return;
        setError(undefined);
        setFieldErrors({});
        setIsSubmitting(true);
        try {
            await api.submitExpenseReport({
                restaurant_id: Number(location), label: label.trim(), amount: amount.trim(), description: description.trim() || null,
            });
            onSaved();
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
            onOpenChange={(open) => { if (!open && !isSubmitting) onClose(); }}
            icon={Receipt}
            title="Log expense"
            submitLabel="Submit for review"
            isSubmitting={isSubmitting}
            isSubmitDisabled={!location || !label.trim() || !amount.trim()}
            error={error}
            onSubmit={submit}
        >
            <NativeSelect
                label="Restaurant"
                value={location}
                options={[{ value: "", label: "Choose a restaurant" }, ...Array.from(locationLabels, ([id, name]) => ({ value: String(id), label: name }))]}
                onChange={(event) => setLocation(event.currentTarget.value)}
                disabled={isSubmitting}
                required
                aria-invalid={Boolean(fieldErrors.restaurant_id)}
                hint={fieldErrors.restaurant_id}
            />
            <Input
                label="Expense label" value={label} onChange={setLabel} maxLength={200} isRequired
                isDisabled={isSubmitting} isInvalid={Boolean(fieldErrors.label)} hint={fieldErrors.label}
            />
            <Input
                label="Amount (₹)" value={amount} onChange={setAmount} inputMode="decimal" isRequired
                isDisabled={isSubmitting} isInvalid={Boolean(fieldErrors.amount)} hint={fieldErrors.amount}
            />
            <TextArea
                label="Description (optional)" value={description} onChange={setDescription} rows={3} maxLength={1000}
                isDisabled={isSubmitting} isInvalid={Boolean(fieldErrors.description)} hint={fieldErrors.description}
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
    const action = decisionLabels[status];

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
            <p className="break-words text-sm text-secondary">{report.label} · {formatRupees(report.amount)} · {report.submitted_by}</p>
            {status === "rejected" && (
                <TextArea label="Rejection reason (optional)" value={reason} onChange={setReason} rows={3} maxLength={1000} isDisabled={isSubmitting} />
            )}
            {status === "reimbursed" && <p className="text-sm text-secondary">Confirm after the submitter has received the reimbursement.</p>}
        </FormModal>
    );
};

export const ExpenseReports = ({
    locationLabels,
    scope = {},
    isAdmin = false,
    isExpanded = true,
    onChange,
    onToggle,
}: {
    locationLabels: LocationLabels;
    scope?: AccountingScope;
    isAdmin?: boolean;
    isExpanded?: boolean;
    onChange?: () => void;
    onToggle?: () => void;
}) => {
    const { restaurantId, from, before } = scope;
    const [page, setPage] = useState(1);
    const [status, setStatus] = useState<ExpenseStatus | "">("");
    const loadExpenses = () => api.listExpenseReports({ restaurantId, from, before }, page, status || undefined);
    const { data, error, isLoading, reload } = useAsync(loadExpenses, [restaurantId, from, before, page, status]);
    const reports = data?.reports;
    const [isLogging, setIsLogging] = useState(false);
    const [selected, setSelected] = useState<ExpenseDecision>();
    const listId = useId();

    const onSaved = (submitted = false) => {
        setIsLogging(false);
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
                                Expense reports
                            </button>
                        </h2>
                        <select
                            aria-label="Expense report status"
                            className="rounded-lg border border-secondary bg-primary px-2 py-1.5 text-sm text-secondary outline-brand focus-visible:outline-2"
                            value={status}
                            onChange={(event) => {
                                setStatus(event.currentTarget.value as ExpenseStatus | "");
                                setPage(1);
                                if (!isExpanded) onToggle?.();
                            }}
                        >
                            <option value="">All statuses</option>
                            {Object.entries(statuses).map(([value, { label }]) => (
                                <option key={value} value={value}>{label}</option>
                            ))}
                        </select>
                    </div>
                )}
                <Button size="sm" iconLeading={Plus} isDisabled={!locationLabels.size} aria-haspopup="dialog" onClick={() => setIsLogging(true)}>
                    Log expense
                </Button>
            </div>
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
                                                {locationLabels.get(report.restaurant_id) ?? `Restaurant #${report.restaurant_id}`} · {report.submitted_by}
                                            </span>
                                        </span>
                                        <span className="text-sm font-semibold text-primary tabular-nums">{formatRupees(report.amount)}</span>
                                        <Badge size="sm" color={statuses[report.status].color}>{statuses[report.status].label}</Badge>
                                        <ChevronRight className="size-4 text-fg-quaternary group-open:rotate-90" aria-hidden="true" />
                                    </summary>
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
                                        {!isAdmin && report.status === "rejected" && (
                                            <Button size="sm" color="secondary" aria-haspopup="dialog" isDisabled={!locationLabels.size} onClick={() => setIsLogging(true)}>
                                                Log new expense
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
            {isLogging && <LogExpenseModal locationLabels={locationLabels} onClose={() => setIsLogging(false)} onSaved={() => onSaved(true)} />}
            {selected && <ExpenseStatusModal {...selected} onClose={() => setSelected(undefined)} onSaved={onSaved} />}
        </section>
    );
};
