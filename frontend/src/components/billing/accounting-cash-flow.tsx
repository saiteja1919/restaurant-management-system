import { StatCardSkeleton } from "@/components/layout/stat-card";
import type { AccountingSummary } from "@/lib/api";
import { formatRupees } from "@/lib/format";

const inflowLabels = [
    ["cash", "Cash"],
    ["card", "Card"],
    ["upi", "UPI"],
    ["total", "Total"],
] as const;

const card = "min-w-0 rounded-xl bg-primary p-4 shadow-xs ring-1 ring-secondary sm:p-5";
const heading = "mb-3 text-md font-semibold text-primary";
const amount = "break-words text-display-xs font-semibold text-primary tabular-nums";

export const AccountingCashFlow = ({ data }: { data?: AccountingSummary }) => (
    <div className="grid gap-3 sm:grid-cols-2 sm:gap-4 xl:grid-cols-4" role="group" aria-label="Cash flow" aria-busy={!data}>
        {data ? (
            <>
                <section className={`${card} sm:col-span-2`}>
                    <h2 className={heading}>Inflow</h2>
                    <dl className="grid grid-cols-2 gap-3 lg:grid-cols-4">
                        {inflowLabels.map(([key, label]) => (
                            <div key={key} className="min-w-0">
                                <dt className="text-sm text-tertiary">{label}</dt>
                                <dd className="text-lg font-semibold break-words text-primary tabular-nums">{formatRupees(data.inflow[key])}</dd>
                            </div>
                        ))}
                    </dl>
                </section>
                <section className={card}>
                    <h2 className={heading}>Outflow</h2>
                    <dl>
                        <dt className="text-sm text-tertiary">Expenses</dt>
                        <dd className={amount}>{formatRupees(data.outflow.expenses)}</dd>
                    </dl>
                </section>
                <section className={card}>
                    <h2 className={heading}>Net</h2>
                    <p className={amount}>{formatRupees(data.net)}</p>
                </section>
            </>
        ) : (
            <>
                <div className="sm:col-span-2">
                    <StatCardSkeleton />
                </div>
                <StatCardSkeleton />
                <StatCardSkeleton />
            </>
        )}
    </div>
);
