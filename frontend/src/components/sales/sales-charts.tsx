import { useState } from "react";
import { motion, useReducedMotion } from "motion/react";
import type { SalesGrouping, SalesReport } from "@/lib/api";
import { formatRupees } from "@/lib/format";
import { cx } from "@/utils/cx";

const number = new Intl.NumberFormat("en-IN");
const compact = new Intl.NumberFormat("en-IN", { notation: "compact", maximumFractionDigits: 1 });
const percent = new Intl.NumberFormat("en-IN", { style: "percent", maximumFractionDigits: 1 });
const shortDate = new Intl.DateTimeFormat("en-IN", { day: "numeric", month: "short", timeZone: "UTC" });
const fullDate = new Intl.DateTimeFormat("en-IN", { dateStyle: "medium", timeZone: "UTC" });
const monthDate = new Intl.DateTimeFormat("en-IN", { month: "short", year: "numeric", timeZone: "UTC" });

interface Bar {
    label: string;
    description: string;
    value: number;
    display: string;
}

const Bars = ({ bars, currency = false, warm = false }: { bars: Bar[]; currency?: boolean; warm?: boolean }) => {
    const reducedMotion = useReducedMotion();
    const [focused, setFocused] = useState<number>();
    const max = bars.reduce((highest, bar) => Math.max(highest, bar.value), 0);
    const step = Math.max(1, Math.ceil(max / 4));
    const selected = bars[focused ?? bars.findIndex((bar) => bar.value === max)] ?? bars[0];
    const labelStep = Math.max(1, Math.ceil(bars.length / 6));

    return (
        <div>
            <div className="flex min-h-8 items-baseline gap-x-2 text-sm">
                <span className="font-semibold text-primary tabular-nums">{selected.display}</span>
                <span className="text-tertiary">{selected.description}</span>
            </div>
            <div className="flex gap-2">
                <div aria-hidden="true" className="flex h-40 shrink-0 flex-col justify-between text-right text-xs text-tertiary tabular-nums">
                    {[4, 3, 2, 1, 0].map((tick) => <span key={tick}>{currency ? "₹" : ""}{compact.format(tick * step)}</span>)}
                </div>
                <div className="min-w-0 flex-1 overflow-x-auto">
                    <div className="relative">
                        <div aria-hidden="true" className="pointer-events-none absolute inset-x-0 top-0 flex h-40 flex-col justify-between py-2">
                            {[4, 3, 2, 1, 0].map((line) => <div key={line} className="border-t border-secondary" />)}
                        </div>
                        <div className="relative grid" style={{ gridTemplateColumns: `repeat(${bars.length}, minmax(14px, 1fr))` }}>
                            {bars.map((bar, index) => (
                                <div className="min-w-0" key={bar.description}>
                                    <button
                                        type="button"
                                        aria-label={`${bar.description}, ${bar.display}`}
                                        aria-pressed={selected === bar}
                                        className="group flex h-40 w-full cursor-pointer items-end justify-center rounded-sm px-px py-2 outline-focus-ring focus-visible:outline-2 focus-visible:-outline-offset-2 sm:px-0.5"
                                        onFocus={() => setFocused(index)}
                                        onPointerEnter={() => setFocused(index)}
                                        onClick={() => setFocused(index)}
                                    >
                                        <motion.span
                                            aria-hidden="true"
                                            initial={reducedMotion ? false : { scaleY: 0 }}
                                            animate={{ scaleY: 1 }}
                                            transition={{ duration: 0.42, delay: Math.min(index, 16) * 0.012, ease: "easeOut" }}
                                            className={cx(
                                                "w-full max-w-11 origin-bottom rounded-t-sm transition-opacity",
                                                warm ? "bg-amber-500 dark:bg-amber-400" : "bg-teal-600 dark:bg-teal-400",
                                                selected !== bar && "opacity-65 group-hover:opacity-100",
                                            )}
                                            style={{ height: `max(${bar.value ? 2 : 0}px, ${(bar.value / (step * 4)) * 100}%)` }}
                                        />
                                    </button>
                                    {index % labelStep === 0 && <span aria-hidden="true" className="block whitespace-nowrap px-0.5 text-xs text-tertiary">{bar.label}</span>}
                                </div>
                            ))}
                        </div>
                    </div>
                </div>
            </div>
        </div>
    );
};

export const SalesTrendChart = ({ trend, grouping }: { trend: SalesReport["trend"]; grouping: SalesGrouping }) => {
    const [showBills, setShowBills] = useState(false);
    const bars = trend.map(({ start, billed, bills }) => {
        const date = new Date(`${start}T00:00:00Z`);
        const label = (grouping === "month" ? monthDate : shortDate).format(date);
        const description = grouping === "month" ? label : `${grouping === "week" ? "Week of " : ""}${fullDate.format(date)}`;
        return { label, description, value: showBills ? bills : Number(billed), display: showBills ? `${number.format(bills)} bills` : formatRupees(billed) };
    });
    return (
        <div className="flex flex-col gap-3">
            <div role="group" aria-label="Trend metric" className="flex w-fit flex-wrap gap-1 rounded-lg border border-secondary bg-secondary_subtle p-1">
                {[false, true].map((bills) => (
                    <button
                        key={String(bills)}
                        type="button"
                        aria-pressed={showBills === bills}
                        onClick={() => setShowBills(bills)}
                        className={cx("rounded-md px-3 py-1.5 text-sm font-medium outline-focus-ring focus-visible:outline-2", showBills === bills ? "bg-primary text-primary shadow-xs" : "text-tertiary hover:text-primary")}
                    >
                        {bills ? "Bill count" : "Billed sales"}
                    </button>
                ))}
            </div>
            <Bars key={String(showBills)} bars={bars} currency={!showBills} />
        </div>
    );
};

export const PeakHoursChart = ({ hours }: { hours: number[] }) => (
    <Bars warm bars={hours.map((value, hour) => ({
        label: `${String(hour).padStart(2, "0")}:00`,
        description: `${String(hour).padStart(2, "0")}:00–${String(hour).padStart(2, "0")}:59 IST`,
        value,
        display: `${number.format(value)} ${value === 1 ? "order" : "orders"}`,
    }))} />
);

const methods = [
    { key: "cash", label: "Cash", color: "#0d9488" },
    { key: "upi", label: "UPI", color: "#6366f1" },
    { key: "card", label: "Card", color: "#f59e0b" },
] as const;

export const PaymentChart = ({ payments, collected }: Pick<SalesReport, "payments" | "collected">) => {
    const reducedMotion = useReducedMotion();
    const total = Number(collected);
    let end = 0;
    const parts = methods.map((method) => {
        const share = total ? Number(payments[method.key]) / total : 0;
        const start = end;
        end += share * 100;
        return { ...method, share, segment: `${method.color} ${start}% ${end}%` };
    });

    return (
        <div className="grid items-center gap-6 sm:grid-cols-[auto_minmax(0,1fr)] lg:grid-cols-1 xl:grid-cols-[auto_minmax(0,1fr)]">
            <motion.div
                aria-hidden="true"
                initial={reducedMotion ? false : { scale: 0.87, opacity: 0 }}
                animate={{ scale: 1, opacity: 1 }}
                transition={{ duration: 0.38, ease: "easeOut" }}
                className="mx-auto grid size-36 place-items-center rounded-full bg-secondary"
                style={total ? { backgroundImage: `conic-gradient(${parts.map((part) => part.segment).join(",")})` } : undefined}
            >
                <div className="flex size-28 flex-col items-center justify-center rounded-full bg-primary p-3 text-center">
                    <span className="text-xs text-tertiary">Collected</span>
                    <span className="max-w-full truncate text-sm font-semibold text-primary tabular-nums" title={formatRupees(collected)}>{formatRupees(collected)}</span>
                </div>
            </motion.div>
            <ul className="divide-y divide-secondary text-sm">
                {parts.map(({ key, label, color, share }) => (
                    <li key={key} className="flex flex-wrap items-center justify-between gap-x-3 gap-y-1 py-2">
                        <span className="flex items-center gap-2 font-medium text-secondary"><span aria-hidden="true" className="size-2.5 rounded-full" style={{ backgroundColor: color }} />{label}</span>
                        <span className="text-right font-semibold text-primary tabular-nums">{formatRupees(payments[key])} <span className="font-normal text-tertiary">· {percent.format(share)}</span></span>
                    </li>
                ))}
            </ul>
        </div>
    );
};
