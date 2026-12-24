import { useId } from "react";
import type { AccountingSummary } from "@/lib/api";
import { formatRupees } from "@/lib/format";
import { cx } from "@/utils/cx";

const methods = [
    ["cash", "Cash"],
    ["card", "Card"],
    ["upi", "UPI"],
    ["total", "Total"],
] as const;

const columns = [
    ["inflow", "Inflow"],
    ["outflow", "Expenses"],
    ["net_by_method", "Net"],
] as const;

const netColor = (value: string) => value.startsWith("-") ? "text-error-primary" : "text-primary";

export const AccountingCashFlow = ({ data }: { data?: AccountingSummary }) => {
    const titleId = useId();
    return (
        <section aria-labelledby={titleId} aria-busy={!data} className="min-w-0 rounded-xl bg-primary shadow-xs ring-1 ring-secondary">
            <div className="flex flex-wrap items-start justify-between gap-4 p-4 sm:p-5">
                <div>
                    <h2 id={titleId} className="text-md font-semibold text-primary">Cash flow</h2>
                    <p className="mt-1 text-sm text-tertiary">Expenses include reimbursed reports.</p>
                </div>
                {data && <div className="min-w-0 sm:text-right">
                    <p className="text-sm text-tertiary">Overall net</p>
                    <p className={cx("break-words text-display-xs font-semibold tabular-nums", netColor(data.net))}>{formatRupees(data.net)}</p>
                </div>}
            </div>
            {data ? (
                <table aria-label="Cash flow by spend method" className="w-full table-fixed text-sm max-sm:block">
                    <thead className="border-y border-secondary bg-secondary/50 text-tertiary max-sm:sr-only">
                        <tr>
                            <th scope="col" className="px-4 py-3 text-left font-medium sm:px-5">Method</th>
                            {columns.map(([key, label]) => <th key={key} scope="col" className={cx("px-4 py-3 text-right font-medium sm:px-5", key === "net_by_method" && "bg-secondary")}>{label}</th>)}
                        </tr>
                    </thead>
                    {methods.map(([method, label]) => {
                        const isTotal = method === "total";
                        const Group = isTotal ? "tfoot" : "tbody";
                        return (
                            <Group key={method} className="max-sm:block">
                                <tr className={cx("border-t border-secondary max-sm:grid max-sm:grid-cols-3", isTotal && "bg-secondary/50 font-semibold")}>
                                    <th scope="row" className="px-4 py-3 text-left font-semibold text-secondary max-sm:col-span-3 max-sm:pb-1 sm:px-5">{label}</th>
                                    {columns.map(([key, columnLabel]) => (
                                        <td key={key} className={cx(
                                            "min-w-0 px-4 py-3 text-right align-top text-primary tabular-nums max-sm:px-3 max-sm:text-left sm:px-5",
                                            key === "net_by_method" && cx("bg-secondary/60 font-semibold", netColor(data.net_by_method[method])),
                                        )}>
                                            <span aria-hidden="true" className="mb-1 block text-xs font-medium text-tertiary sm:hidden">{columnLabel}</span>
                                            <span className="break-words">{formatRupees(data[key][method])}</span>
                                        </td>
                                    ))}
                                </tr>
                            </Group>
                        );
                    })}
                </table>
            ) : (
                <div role="status" className="space-y-4 border-t border-secondary p-4 sm:p-5">
                    <span className="sr-only">Loading cash flow</span>
                    {methods.map(([method]) => <div key={method} className="h-10 animate-pulse rounded bg-secondary" />)}
                </div>
            )}
        </section>
    );
};
