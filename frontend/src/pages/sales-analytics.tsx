import { type FormEvent, type ReactNode, useState } from "react";
import { today } from "@internationalized/date";
import { Button } from "@/components/base/buttons/button";
import { ErrorBanner } from "@/components/feedback/error-banner";
import { PageHeader } from "@/components/layout/page-header";
import { PaymentChart, PeakHoursChart, SalesTrendChart } from "@/components/sales/sales-charts";
import { api, type SalesFilters, type SalesGrouping, type SalesItem, type SalesReport } from "@/lib/api";
import { formatRupees } from "@/lib/format";
import { useAsync } from "@/lib/use-async";
import { cx } from "@/utils/cx";

const count = new Intl.NumberFormat("en-IN");
const decimal = new Intl.NumberFormat("en-IN", { maximumFractionDigits: 1 });
const percent = new Intl.NumberFormat("en-IN", { style: "percent", maximumFractionDigits: 1 });
const initialFilters = (): SalesFilters => {
    const end = today("Asia/Kolkata");
    return { restaurant_id: "", start_date: end.subtract({ days: 29 }).toString(), end_date: end.toString(), group_by: "day" };
};
const fieldClass = "h-10 min-w-0 w-full rounded-lg border border-primary bg-primary px-3 text-sm text-primary shadow-xs outline-focus-ring focus:outline-2";
const groupings: Record<SalesGrouping, string> = { day: "Daily", week: "Weekly", month: "Monthly" };

const Panel = ({ title, detail, children }: { title: string; detail?: string; children: ReactNode }) => (
    <section className="min-w-0 rounded-2xl border border-secondary bg-primary p-4 shadow-xs sm:p-5">
        <h2 className="text-lg font-semibold text-primary">{title}</h2>
        {detail && <p className="mt-1 text-sm text-tertiary">{detail}</p>}
        <div className="mt-4">{children}</div>
    </section>
);

const Empty = ({ children }: { children: ReactNode }) => (
    <div className="rounded-xl border border-dashed border-secondary px-4 py-5 text-center text-sm text-tertiary">{children}</div>
);

const Summary = ({ report }: { report: SalesReport }) => {
    const metrics = [
        ["Billed sales", formatRupees(report.billed)],
        ["Collected", formatRupees(report.collected)],
        ["Outstanding", formatRupees(report.outstanding)],
        ["Finalized bills", count.format(report.bills)],
        ["Average bill", formatRupees(report.average_bill)],
    ];
    return (
        <dl className="grid grid-cols-2 gap-3 sm:grid-cols-3 xl:grid-cols-5">
            {metrics.map(([label, value], index) => (
                <div key={label} className={cx(
                    "min-w-0 rounded-2xl border p-4 shadow-xs",
                    index === 0 ? "col-span-2 border-teal-700 bg-teal-800 text-white sm:col-span-1 dark:border-teal-600 dark:bg-teal-900"
                        : "border-secondary bg-primary text-primary",
                )}>
                    <dt className={cx("text-sm font-medium", index === 0 ? "text-teal-100" : "text-tertiary")}>{label}</dt>
                    <dd className="mt-2 break-words text-xl font-semibold tracking-tight tabular-nums">{value}</dd>
                </div>
            ))}
        </dl>
    );
};

const Items = ({ items, slow = false }: { items: SalesItem[]; slow?: boolean }) => {
    if (items.length === 0) return <Empty>No items sold in this date range.</Empty>;
    const max = Math.max(...items.map((item) => item.units));
    return (
        <ul className="divide-y divide-secondary">
            {items.map((item) => (
                <li key={item.id} className="grid grid-cols-[minmax(0,1fr)_auto] gap-x-4 gap-y-1 py-2.5 text-sm">
                    <span className="font-medium text-primary">{item.name}</span>
                    <span className="text-right font-semibold text-primary tabular-nums">{formatRupees(item.sales)}</span>
                    <span aria-hidden="true" className="self-center overflow-hidden rounded-full bg-secondary">
                        <span className={cx("block h-1.5 rounded-full", slow ? "bg-amber-500" : "bg-teal-600 dark:bg-teal-400")} style={{ width: `${(item.units / max) * 100}%` }} />
                    </span>
                    <span className="text-right text-xs text-tertiary tabular-nums">{count.format(item.units)} units</span>
                </li>
            ))}
        </ul>
    );
};

const Customers = ({ insights, bills }: { insights: SalesReport["customers"]; bills: number }) => {
    const [page, setPage] = useState(0);
    const pageSize = 8;
    const { customers, identified_bills: identified, repeat_customers: repeat } = insights;
    const lastPage = Math.ceil(customers.length / pageSize) - 1;

    return (
        <Panel title="Customer insights" detail="Spend and repeat visits within the selected dates and restaurants.">
            <dl className="mb-4 grid grid-cols-2 gap-3 rounded-xl bg-secondary_subtle p-3 text-sm sm:grid-cols-4">
                {[
                    ["Customers", count.format(customers.length)],
                    ["Repeat customers", count.format(repeat)],
                    ["Avg. visits", decimal.format(customers.length ? identified / customers.length : 0)],
                    ["Contact coverage", percent.format(bills ? identified / bills : 0)],
                ].map(([label, value]) => (
                    <div key={label}><dt className="text-tertiary">{label}</dt><dd className="mt-1 text-lg font-semibold text-primary tabular-nums">{value}</dd></div>
                ))}
            </dl>
            {customers.length === 0 ? <Empty>No bills with a usable phone or email in this date range.</Empty> : (
                <>
                    <div className="overflow-x-auto">
                        <table className="w-full text-sm">
                            <thead className="text-tertiary">
                                <tr><th scope="col" className="pb-2 text-left font-medium">Customer</th><th scope="col" className="px-2 pb-2 text-right font-medium">Visits</th><th scope="col" className="pb-2 text-right font-medium">Billed spend</th></tr>
                            </thead>
                            <tbody className="divide-y divide-secondary">
                                {customers.slice(page * pageSize, (page + 1) * pageSize).map((customer, index) => (
                                    <tr key={page * pageSize + index}>
                                        <td className="py-2 pr-2 font-medium text-primary">{customer.name}<span className="block text-xs font-normal text-tertiary">{customer.contact}</span></td>
                                        <td className="px-2 text-right text-secondary tabular-nums">{count.format(customer.visits)}</td>
                                        <td className="text-right font-semibold text-primary tabular-nums">{formatRupees(customer.billed)}</td>
                                    </tr>
                                ))}
                            </tbody>
                        </table>
                    </div>
                    {lastPage > 0 && (
                        <div className="mt-3 flex flex-wrap items-center justify-between gap-2 border-t border-secondary pt-3">
                            <span className="text-sm text-tertiary">Page {page + 1} of {lastPage + 1}</span>
                            <div className="flex gap-2">
                                <Button size="sm" color="secondary" isDisabled={page === 0} onClick={() => setPage(page - 1)}>Previous</Button>
                                <Button size="sm" color="secondary" isDisabled={page === lastPage} onClick={() => setPage(page + 1)}>Next</Button>
                            </div>
                        </div>
                    )}
                </>
            )}
        </Panel>
    );
};

const Report = ({ filters }: { filters: SalesFilters }) => {
    const { data, error, isLoading, reload } = useAsync(() => api.getSalesReport(filters), [filters]);

    if (isLoading) return <p role="status" className="rounded-xl border border-secondary bg-primary p-5 text-sm text-tertiary">Loading sales report…</p>;
    if (error) return <ErrorBanner error={error} onRetry={reload} />;
    if (!data) return null;

    return (
        <div className="flex flex-col gap-4">
            <Summary report={data} />
            {!data.bills && <Empty>No finalized bills in this date range.</Empty>}
            {data.undated_bills > 0 && (
                <p className="rounded-lg border border-warning_subtle bg-warning-primary/10 px-4 py-3 text-sm text-secondary">
                    Older bills excluded because their checkout date is missing: {count.format(data.undated_bills)}.
                </p>
            )}
            <div className="grid gap-4 lg:grid-cols-[minmax(0,1.7fr)_minmax(0,1fr)]">
                <Panel title="Sales trend" detail={`${groupings[filters.group_by]} by checkout date`}>
                    <SalesTrendChart trend={data.trend} grouping={filters.group_by} />
                </Panel>
                <Panel title="Payment split" detail="Collections on bills checked out in this period">
                    <PaymentChart payments={data.payments} collected={data.collected} />
                </Panel>
            </div>
            <Panel title="Peak hours" detail="Order opening hour for finalized bills · IST">
                <PeakHoursChart hours={data.hourly_orders} />
            </Panel>
            <div className="grid gap-4 md:grid-cols-2">
                <Panel title="Top-selling items" detail="Most units sold · Item value before discounts and charges">
                    <Items items={data.top_items} />
                </Panel>
                <Panel title="Slow-moving items" detail="Fewest units sold · Items with at least one sale">
                    <Items items={data.slow_items} slow />
                    {data.zero_sales_items.length > 0 && (
                        <details className="mt-3 rounded-lg bg-secondary_subtle px-3 py-2 text-sm text-secondary">
                            <summary className="cursor-pointer font-medium">Available today with zero sales ({count.format(data.zero_sales_items.length)})</summary>
                            <ul className="mt-2 grid max-h-52 gap-2 overflow-auto">{data.zero_sales_items.map((item) => <li key={item.id}>{item.name}</li>)}</ul>
                        </details>
                    )}
                </Panel>
            </div>
            <div className="grid items-start gap-4 md:grid-cols-[minmax(0,1fr)_minmax(0,1.5fr)]">
                <Panel title="Table usage" detail="Finalized dine-in bills by final table">
                    {data.tables.length ? (
                        <ul className="max-h-96 divide-y divide-secondary overflow-auto text-sm">
                            {data.tables.map((table) => (
                                <li key={`${table.restaurant_id}:${table.number}`} className="flex items-center justify-between gap-3 py-2.5 pr-1">
                                    <div className="min-w-0"><p className="font-medium text-primary">{table.name}</p><p className="text-xs text-tertiary">{table.restaurant} · {table.location}</p></div>
                                    <span className="shrink-0 font-semibold text-secondary tabular-nums">{count.format(table.bills)} {table.bills === 1 ? "bill" : "bills"}</span>
                                </li>
                            ))}
                        </ul>
                    ) : <Empty>No dine-in bills in this date range.</Empty>}
                </Panel>
                <Customers insights={data.customers} bills={data.bills} />
            </div>
        </div>
    );
};

export const SalesAnalytics = () => {
    const [filters, setFilters] = useState(initialFilters);
    const [draft, setDraft] = useState(filters);
    const restaurants = useAsync(() => api.listRestaurants(true));
    const apply = (event: FormEvent<HTMLFormElement>) => {
        event.preventDefault();
        setFilters(draft);
    };

    return (
        <>
            <PageHeader title="Sales Analytics" />
            <form onSubmit={apply} className="mb-4 grid grid-cols-2 items-end gap-3 rounded-2xl border border-secondary bg-primary p-4 shadow-xs md:grid-cols-4 xl:grid-cols-[minmax(0,1.4fr)_repeat(3,minmax(0,1fr))_auto]">
                <label className="col-span-2 flex min-w-0 flex-col gap-1.5 text-sm font-medium text-secondary md:col-span-1">
                    Restaurant
                    <select className={fieldClass} value={draft.restaurant_id} onChange={(event) => setDraft({ ...draft, restaurant_id: event.target.value })}>
                        <option value="">All restaurants</option>
                        {restaurants.data?.map((branch) => <option value={branch.id} key={branch.id}>{branch.name} · {branch.location}</option>)}
                    </select>
                </label>
                <label className="flex min-w-0 flex-col gap-1.5 text-sm font-medium text-secondary">
                    From
                    <input className={fieldClass} type="date" required max={draft.end_date} value={draft.start_date} onChange={(event) => setDraft({ ...draft, start_date: event.target.value })} />
                </label>
                <label className="flex min-w-0 flex-col gap-1.5 text-sm font-medium text-secondary">
                    To
                    <input className={fieldClass} type="date" required min={draft.start_date} value={draft.end_date} onChange={(event) => setDraft({ ...draft, end_date: event.target.value })} />
                </label>
                <label className="flex min-w-0 flex-col gap-1.5 text-sm font-medium text-secondary">
                    Group by
                    <select className={fieldClass} value={draft.group_by} onChange={(event) => setDraft({ ...draft, group_by: event.target.value as SalesGrouping })}>
                        {Object.entries(groupings).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
                    </select>
                </label>
                <Button type="submit" size="md">Apply filters</Button>
            </form>
            {restaurants.error && <div className="mb-4"><ErrorBanner error={restaurants.error} onRetry={restaurants.reload} /></div>}
            <Report key={JSON.stringify(filters)} filters={filters} />
        </>
    );
};
