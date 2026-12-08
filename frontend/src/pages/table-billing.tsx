import { useMemo, useState } from "react";
import { ArrowLeft, CheckCircle, Minus, Plus, SearchLg, Trash01 } from "@untitledui/icons";
import { useParams } from "react-router";
import { Button } from "@/components/base/buttons/button";
import { ButtonUtility } from "@/components/base/buttons/button-utility";
import { Input } from "@/components/base/input/input";
import { PaymentModal } from "@/components/billing/payment-modal";
import { RemoveItemModal } from "@/components/billing/remove-item-modal";
import { ErrorBanner, InlineError } from "@/components/feedback/error-banner";
import { PageHeader } from "@/components/layout/page-header";
import { type Bill, type BillItem, type MenuItem, api } from "@/lib/api";
import { formatRupees, fromPaise, plural, toPaise } from "@/lib/format";
import { useAsync } from "@/lib/use-async";

/** An item picked but not yet sent to the bill. */
interface DraftLine {
    item: MenuItem;
    portion: string;
    quantity: number;
}

const portionName = (portion: string) => (portion === "standard" ? "" : portion);

const Receipt = ({ bill, backHref }: { bill: Bill; backHref: string }) => (
    <div className="mx-auto flex max-w-md flex-col gap-5 rounded-2xl bg-primary p-6 shadow-xs ring-1 ring-secondary">
        <div className="flex flex-col items-center gap-2 text-center">
            <CheckCircle className="size-10 text-fg-success-primary" aria-hidden="true" />
            <h1 className="text-xl font-semibold text-primary">{formatRupees(bill.total)} received</h1>
            <p className="text-sm text-tertiary">
                {bill.payment?.method === "upi" ? "UPI" : "Cash"} from {bill.payment?.customer.name} · {bill.payment?.customer.phone}
            </p>
            <p className="text-sm text-tertiary">
                Table {bill.table_number} · Bill #{bill.id}
            </p>
        </div>
        <ul className="divide-y divide-secondary border-y border-secondary">
            {bill.items.map((i) => (
                <li key={i.id} className="flex justify-between gap-3 py-2 text-sm">
                    <span className="text-secondary">
                        {i.quantity} × {i.name} <span className="text-tertiary">{portionName(i.portion)}</span>
                    </span>
                    <span className="text-primary tabular-nums">{formatRupees(i.amount)}</span>
                </li>
            ))}
        </ul>
        <Button size="lg" href={backHref}>
            Back to tables
        </Button>
    </div>
);

export const TableBilling = () => {
    const params = useParams();
    const restaurantId = Number(params.restaurantId);
    const table = Number(params.table);
    const backHref = `/restaurants/${restaurantId}/tables`;

    const restaurant = useAsync(() => api.getRestaurant(restaurantId), [restaurantId]);
    const menu = useAsync(async () => {
        const menus = await api.listRestaurantMenus(restaurantId);
        return (await Promise.all(menus.map((m) => api.getMenu(m.id)))).flatMap((m) => m.items);
    }, [restaurantId]);
    const openBill = useAsync(
        async () => (await api.listOpenBills(restaurantId)).find((b) => b.table_number === table) ?? null,
        [restaurantId, table],
    );

    const [draft, setDraft] = useState<DraftLine[]>([]);
    const [query, setQuery] = useState("");
    const [isSending, setIsSending] = useState(false);
    const [sendError, setSendError] = useState<string>();
    const [removing, setRemoving] = useState<BillItem>();
    const [isPaying, setIsPaying] = useState(false);
    const [paidBill, setPaidBill] = useState<Bill>();

    const bill = openBill.data;
    const groups = useMemo(() => {
        const q = query.trim().toLowerCase();
        const byCategory = new Map<string, { category: string; items: MenuItem[] }>();
        for (const item of menu.data ?? []) {
            if (q && !item.name.toLowerCase().includes(q) && !item.category.toLowerCase().includes(q)) continue;
            const key = item.category.toLowerCase();
            const group = byCategory.get(key) ?? { category: item.category, items: [] };
            group.items.push(item);
            byCategory.set(key, group);
        }
        return [...byCategory.values()];
    }, [menu.data, query]);

    const change = (item: MenuItem, portion: string, by: number) =>
        setDraft((lines) => {
            const isLine = (l: DraftLine) => l.item.id === item.id && l.portion === portion;
            if (!lines.some(isLine)) return by > 0 ? [...lines, { item, portion, quantity: by }] : lines;
            return lines.map((l) => (isLine(l) ? { ...l, quantity: l.quantity + by } : l)).filter((l) => l.quantity > 0);
        });

    const draftTotal = fromPaise(draft.reduce((sum, l) => sum + toPaise(l.item.prices[l.portion]) * l.quantity, 0));
    const draftCount = draft.reduce((n, l) => n + l.quantity, 0);

    const send = async () => {
        setIsSending(true);
        setSendError(undefined);
        try {
            await api.addToTable(
                restaurantId,
                table,
                draft.map((l) => ({ menu_item_id: l.item.id, portion: l.portion, quantity: l.quantity })),
            );
            setDraft([]);
            await openBill.reload();
        } catch (err) {
            setSendError((err as Error).message);
        } finally {
            setIsSending(false);
        }
    };

    if (paidBill) return <Receipt bill={paidBill} backHref={backHref} />;

    const error = restaurant.error ?? menu.error ?? openBill.error;
    const r = restaurant.data;
    const isKnownTable = !r || (Number.isInteger(table) && table >= 1 && table <= r.table_count);

    return (
        <>
            <Button href={backHref} color="link-gray" size="sm" iconLeading={ArrowLeft} className="mb-6">
                All tables
            </Button>
            <PageHeader
                title={isKnownTable ? `Table ${table}` : "Table not found"}
                description={r && (bill ? `${r.name} · Bill #${bill.id}, opened by ${bill.opened_by}` : r.name)}
            />
            {error && (
                <div className="mb-6">
                    <ErrorBanner error={error} onRetry={() => void Promise.all([restaurant.reload(), menu.reload(), openBill.reload()])} />
                </div>
            )}

            {isKnownTable && (
                <div className="grid grid-cols-1 items-start gap-6 max-lg:pb-20 lg:grid-cols-5">
                    {/* Menu */}
                    <section aria-label="Menu" className="flex min-w-0 flex-col gap-5 lg:col-span-3">
                        <Input size="sm" icon={SearchLg} placeholder="Search items" aria-label="Search items" value={query} onChange={setQuery} />
                        {groups.length === 0 && (
                            <p className="rounded-xl bg-primary px-4 py-10 text-center text-sm text-tertiary ring-1 ring-secondary">
                                {menu.isLoading ? "Loading menu…" : query ? `Nothing matches “${query}”.` : "This restaurant has no menu items yet. Ask an admin to assign a menu."}
                            </p>
                        )}
                        {groups.map((group) => (
                            <div key={group.category}>
                                <h2 className="mb-2 text-sm font-semibold text-secondary">{group.category}</h2>
                                <ul className="divide-y divide-secondary rounded-xl bg-primary shadow-xs ring-1 ring-secondary">
                                    {group.items.map((item) => (
                                        <li key={item.id} className="flex flex-wrap items-center justify-between gap-x-4 gap-y-2 px-4 py-3">
                                            <p className="text-sm font-medium text-primary">{item.name}</p>
                                            <div className="flex flex-wrap gap-2">
                                                {Object.entries(item.prices).map(([portion, price]) => (
                                                    <Button
                                                        key={portion}
                                                        size="sm"
                                                        color="secondary"
                                                        iconLeading={Plus}
                                                        aria-label={`Add ${item.name} ${portionName(portion)}`.trim()}
                                                        onClick={() => change(item, portion, 1)}
                                                    >
                                                        {`${portionName(portion)} ${formatRupees(price)}`.trim()}
                                                    </Button>
                                                ))}
                                            </div>
                                        </li>
                                    ))}
                                </ul>
                            </div>
                        ))}
                    </section>

                    {/* Bill */}
                    <section id="bill" aria-label="Bill" className="flex scroll-mt-28 flex-col gap-4 rounded-xl bg-primary p-5 shadow-xs ring-1 ring-secondary lg:sticky lg:top-6 lg:col-span-2">
                        {draft.length > 0 && (
                            <div className="flex flex-col gap-3 rounded-lg bg-secondary p-3">
                                <h2 className="text-sm font-semibold text-secondary">New items</h2>
                                <ul className="flex flex-col gap-2">
                                    {draft.map((l) => (
                                        <li key={`${l.item.id}-${l.portion}`} className="flex items-center justify-between gap-2 text-sm">
                                            <span className="min-w-0 text-primary">
                                                {l.item.name} <span className="text-tertiary">{portionName(l.portion)}</span>
                                            </span>
                                            <span className="flex shrink-0 items-center gap-1">
                                                <ButtonUtility size="xs" color="secondary" icon={Minus} tooltip="One less" onClick={() => change(l.item, l.portion, -1)} />
                                                <span className="w-7 text-center font-semibold text-primary tabular-nums">{l.quantity}</span>
                                                <ButtonUtility size="xs" color="secondary" icon={Plus} tooltip="One more" onClick={() => change(l.item, l.portion, 1)} />
                                            </span>
                                        </li>
                                    ))}
                                </ul>
                                <InlineError message={sendError} />
                                <Button size="md" isLoading={isSending} showTextWhileLoading onClick={() => void send()}>
                                    {`${bill ? "Add to bill" : "Start bill"} · ${formatRupees(draftTotal)}`}
                                </Button>
                            </div>
                        )}

                        <h2 className="text-md font-semibold text-primary">Bill</h2>
                        {bill ? (
                            <>
                                <ul className="divide-y divide-secondary">
                                    {bill.items.map((i) => (
                                        <li key={i.id} className="flex items-center gap-3 py-2.5 text-sm">
                                            <div className="min-w-0 flex-1">
                                                <p className="text-primary">
                                                    {i.name} <span className="text-tertiary">{portionName(i.portion)}</span>
                                                </p>
                                                <p className="text-tertiary tabular-nums">
                                                    {i.quantity} × {formatRupees(i.unit_price)}
                                                </p>
                                            </div>
                                            <span className="font-medium text-primary tabular-nums">{formatRupees(i.amount)}</span>
                                            <ButtonUtility size="xs" color="tertiary" icon={Trash01} tooltip={`Remove ${i.name}`} onClick={() => setRemoving(i)} />
                                        </li>
                                    ))}
                                </ul>
                                <div className="flex items-center justify-between border-t border-secondary pt-4">
                                    <span className="text-md font-semibold text-primary">Total</span>
                                    <span className="text-xl font-semibold text-primary tabular-nums">{formatRupees(bill.total)}</span>
                                </div>
                                <Button size="lg" isDisabled={draft.length > 0} onClick={() => setIsPaying(true)}>
                                    Collect payment
                                </Button>
                                {draft.length > 0 && <p className="text-sm text-tertiary">Add the new items to the bill, or remove them, before collecting payment.</p>}
                            </>
                        ) : (
                            <p className="text-sm text-tertiary">{openBill.isLoading ? "Loading…" : "This table is free. Pick items from the menu to start a bill."}</p>
                        )}
                    </section>
                </div>
            )}

            {/* On phones the bill is below the menu, so keep it one tap away. */}
            {isKnownTable && (bill || draft.length > 0) && (
                <div className="fixed inset-x-0 bottom-0 z-30 border-t border-secondary bg-primary p-3 lg:hidden">
                    <Button size="lg" className="w-full" onClick={() => document.getElementById("bill")?.scrollIntoView({ behavior: "smooth" })}>
                        {draft.length > 0 ? `Review ${plural(draftCount, "new item")} · ${formatRupees(draftTotal)}` : `View bill · ${formatRupees(bill!.total)}`}
                    </Button>
                </div>
            )}

            {bill && (
                <>
                    <RemoveItemModal billId={bill.id} item={removing} onClose={() => setRemoving(undefined)} onRemoved={() => void openBill.reload()} />
                    <PaymentModal isOpen={isPaying} onOpenChange={setIsPaying} bill={bill} onPaid={setPaidBill} onConflict={() => void openBill.reload()} />
                </>
            )}
        </>
    );
};
