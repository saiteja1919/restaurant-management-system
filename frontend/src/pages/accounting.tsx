import { useState } from "react";
import { BankNote01, QrCode01, Wallet02 } from "@untitledui/icons";
import { Badge } from "@/components/base/badges/badges";
import { Button } from "@/components/base/buttons/button";
import { Input } from "@/components/base/input/input";
import { NativeSelect } from "@/components/base/select/select-native";
import { ErrorBanner } from "@/components/feedback/error-banner";
import { PageHeader } from "@/components/layout/page-header";
import { StatCard } from "@/components/layout/stat-card";
import { type PaymentMethod, api } from "@/lib/api";
import { formatRupees, plural } from "@/lib/format";
import { useAsync } from "@/lib/use-async";

const PAGE_SIZE = 50;

/** Start of a local day, `addDays` later, as an ISO time. */
const dayStart = (date: string, addDays = 0) => {
    if (!date) return undefined;
    const [year, month, day] = date.split("-").map(Number);
    return new Date(year, month - 1, day + addDays).toISOString();
};

const formatTime = (iso: string) => new Date(iso).toLocaleString("en-IN", { dateStyle: "medium", timeStyle: "short" });

export const Accounting = () => {
    const [restaurantId, setRestaurantId] = useState("");
    const [method, setMethod] = useState("");
    const [from, setFrom] = useState("");
    const [to, setTo] = useState("");
    const [page, setPage] = useState(0);

    const restaurants = useAsync(api.listRestaurants);
    const { data, error, isLoading, reload } = useAsync(
        () =>
            api.listAccounting({
                restaurant_id: restaurantId ? Number(restaurantId) : undefined,
                method: (method || undefined) as PaymentMethod | undefined,
                received_from: dayStart(from),
                received_before: dayStart(to, 1),
                limit: PAGE_SIZE,
                offset: page * PAGE_SIZE,
            }),
        [restaurantId, method, from, to, page],
    );

    const filter = (set: (value: string) => void) => (value: string) => {
        set(value);
        setPage(0);
    };
    const restaurantName = (id: number) => restaurants.data?.find((r) => r.id === id)?.name ?? `#${id}`;

    return (
        <>
            <PageHeader title="Accounting" description="Every payment collected, with who paid and who received it." />
            {error && (
                <div className="mb-6">
                    <ErrorBanner error={error} onRetry={reload} />
                </div>
            )}

            <div className="mb-6 grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
                <NativeSelect
                    label="Restaurant"
                    value={restaurantId}
                    onChange={(e) => filter(setRestaurantId)(e.target.value)}
                    options={[{ label: "All restaurants", value: "" }, ...(restaurants.data ?? []).map((r) => ({ label: r.name, value: String(r.id) }))]}
                />
                <NativeSelect
                    label="Method"
                    value={method}
                    onChange={(e) => filter(setMethod)(e.target.value)}
                    options={[
                        { label: "UPI and cash", value: "" },
                        { label: "UPI", value: "upi" },
                        { label: "Cash", value: "cash" },
                    ]}
                />
                <Input label="From" type="date" value={from} onChange={filter(setFrom)} />
                <Input label="To" type="date" value={to} onChange={filter(setTo)} />
            </div>

            <div className="mb-6 grid grid-cols-1 gap-3 sm:grid-cols-3 sm:gap-4">
                <StatCard label="Total received" value={data ? formatRupees(data.total) : "–"} icon={Wallet02} hint={data && plural(data.count, "payment")} />
                <StatCard label="UPI" value={data ? formatRupees(data.upi_total) : "–"} icon={QrCode01} />
                <StatCard label="Cash" value={data ? formatRupees(data.cash_total) : "–"} icon={BankNote01} />
            </div>

            <div className="overflow-x-auto rounded-xl bg-primary shadow-xs ring-1 ring-secondary">
                <table className="w-full text-left text-sm whitespace-nowrap">
                    <thead className="border-b border-secondary bg-secondary text-xs font-semibold text-quaternary">
                        <tr>
                            {["Received", "Bill", "Customer", "Method", "Received by"].map((h) => (
                                <th key={h} className="px-4 py-3">
                                    {h}
                                </th>
                            ))}
                            <th className="px-4 py-3 text-right">Amount</th>
                        </tr>
                    </thead>
                    <tbody className="divide-y divide-secondary">
                        {data?.entries.map((e) => (
                            <tr key={e.id}>
                                <td className="px-4 py-3 text-tertiary">{formatTime(e.received_at)}</td>
                                <td className="px-4 py-3">
                                    <p className="font-medium text-primary">{restaurantName(e.restaurant_id)}</p>
                                    <p className="text-tertiary">
                                        Table {e.table_number} · Bill #{e.bill_id}
                                    </p>
                                </td>
                                <td className="px-4 py-3">
                                    <p className="text-primary">{e.customer.name}</p>
                                    <p className="text-tertiary">{e.customer.phone}</p>
                                </td>
                                <td className="px-4 py-3">
                                    <Badge color={e.method === "upi" ? "blue" : "success"} size="sm">
                                        {e.method === "upi" ? "UPI" : "Cash"}
                                    </Badge>
                                    {e.upi_reference && <p className="mt-1 text-xs text-tertiary">{e.upi_reference}</p>}
                                </td>
                                <td className="px-4 py-3 text-tertiary">{e.received_by}</td>
                                <td className="px-4 py-3 text-right font-semibold text-primary tabular-nums">{formatRupees(e.amount)}</td>
                            </tr>
                        ))}
                    </tbody>
                </table>
                {!data?.entries.length && <p className="px-4 py-12 text-center text-sm text-tertiary">{isLoading ? "Loading payments…" : "No payments match."}</p>}
            </div>

            {data && data.count > PAGE_SIZE && (
                <div className="mt-4 flex items-center justify-between">
                    <Button size="sm" color="secondary" isDisabled={page === 0} onClick={() => setPage(page - 1)}>
                        Newer
                    </Button>
                    <span className="text-sm text-tertiary">
                        Page {page + 1} of {Math.ceil(data.count / PAGE_SIZE)}
                    </span>
                    <Button size="sm" color="secondary" isDisabled={(page + 1) * PAGE_SIZE >= data.count} onClick={() => setPage(page + 1)}>
                        Older
                    </Button>
                </div>
            )}
        </>
    );
};
