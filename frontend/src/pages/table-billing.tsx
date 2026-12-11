import { useMemo, useState } from "react";
import { ArrowLeft, CheckCircle, Edit01, Minus, Plus, SearchLg, Trash01 } from "@untitledui/icons";
import { useNavigate, useParams, useSearchParams } from "react-router";
import { Button } from "@/components/base/buttons/button";
import { ButtonUtility } from "@/components/base/buttons/button-utility";
import { Input } from "@/components/base/input/input";
import { PaymentModal } from "@/components/billing/payment-modal";
import { RemoveItemModal } from "@/components/billing/remove-item-modal";
import { ErrorBanner, InlineError } from "@/components/feedback/error-banner";
import { FormModal } from "@/components/feedback/form-modal";
import { PageHeader } from "@/components/layout/page-header";
import { type MenuItem, type OrderLine, type TableOrder, type TableOrderBilling, api } from "@/lib/api";
import { formatRupees, fromPaise, plural, toPaise } from "@/lib/format";
import { useAsync } from "@/lib/use-async";

/** An item picked but not yet sent to the bill. */
interface DraftLine {
    item: MenuItem;
    portion: string;
    quantity: number;
}

const portionName = (portion: string) => (portion === "standard" ? "" : portion);
const lineTotal = (item: OrderLine) => fromPaise(toPaise(item.unit_price) * item.quantity);
const paymentLabels = { card: "Card", upi: "UPI", cash: "Cash" };

const Receipt = ({ order, bill, itemName, backHref }: { order: TableOrder; bill: TableOrderBilling; itemName: (id: number) => string; backHref: string }) => (
    <div className="mx-auto flex max-w-md flex-col gap-5 rounded-2xl bg-primary p-6 shadow-xs ring-1 ring-secondary">
        <div className="flex flex-col items-center gap-2 text-center">
            <CheckCircle className="size-10 text-fg-success-primary" aria-hidden="true" />
            <h1 className="text-xl font-semibold text-primary">{bill.payment ? `${formatRupees(bill.payment.amount)} received` : "Order settled"}</h1>
            <p className="text-sm text-tertiary">{bill.payment ? paymentLabels[bill.payment.method] : "Zero balance"}</p>
            <p className="text-sm text-tertiary">
                Table {order.table_number} · Order #{order.id}
            </p>
            <p className="text-sm text-tertiary">{[order.customer_name, order.customer_phone, order.customer_email].filter(Boolean).join(" · ")}</p>
        </div>
        <ul className="divide-y divide-secondary border-y border-secondary">
            {order.items.map((i) => (
                <li key={i.id} className="flex justify-between gap-3 py-2 text-sm">
                    <span className="text-secondary">
                        {i.quantity} × {itemName(i.menu_item_id)} <span className="text-tertiary">{portionName(i.portion)}</span>
                    </span>
                    <span className="text-primary tabular-nums">{formatRupees(lineTotal(i))}</span>
                </li>
            ))}
        </ul>
        <BillTotals bill={bill} />
        <Button size="lg" href={backHref}>
            Back to tables
        </Button>
    </div>
);

const BillTotals = ({ bill }: { bill: TableOrderBilling }) => (
    <dl className="flex flex-col gap-2 border-t border-secondary pt-4 text-sm tabular-nums">
        <div className="flex justify-between text-secondary">
            <dt>Subtotal</dt>
            <dd>{formatRupees(bill.total)}</dd>
        </div>
        {bill.promo_code && (
            <div className="flex justify-between text-secondary">
                <dt>Discount · {bill.promo_code}</dt>
                <dd>−{formatRupees(bill.discount)}</dd>
            </div>
        )}
        <div className="flex items-center justify-between font-semibold text-primary">
            <dt>{bill.settled ? "Final total" : "Amount due"}</dt>
            <dd className="text-xl">{formatRupees(bill.amount_due)}</dd>
        </div>
    </dl>
);

export const TableBilling = () => {
    const params = useParams();
    const restaurantId = Number(params.restaurantId);
    const table = Number(params.table);
    return <TableOrderEditor key={`${restaurantId}/${table}`} restaurantId={restaurantId} table={table} />;
};

type OrderAction = "customer" | "promo" | "transfer" | "abandon";

const actionTitles = {
    customer: "Customer details",
    promo: "Promo code",
    transfer: "Transfer table",
    abandon: "Abandon order",
} as const;

const OrderActionModal = ({
    action,
    order,
    bill,
    tableCount,
    onClose,
    onSaved,
}: {
    action: OrderAction;
    order: TableOrder;
    bill: TableOrderBilling;
    tableCount: number;
    onClose: () => void;
    onSaved: (destination: number) => void;
}) => {
    const [name, setName] = useState(order.customer_name ?? "");
    const [phone, setPhone] = useState(order.customer_phone ?? "");
    const [email, setEmail] = useState(order.customer_email ?? "");
    const [value, setValue] = useState(action === "promo" ? (bill.promo_code ?? "") : "");
    const [isSubmitting, setIsSubmitting] = useState(false);
    const [error, setError] = useState<string>();
    const destination = Number(value);
    const title = actionTitles[action];
    const validDestination = Number.isInteger(destination) && destination >= 1 && destination <= tableCount && destination !== order.table_number;
    const invalid = action === "transfer" ? !validDestination : action === "abandon" && !value.trim();

    const submit = async () => {
        if (invalid) return;
        setIsSubmitting(true);
        setError(undefined);
        try {
            switch (action) {
                case "customer":
                    await api.updateOrderCustomer(order.id, {
                        customer_name: name.trim() || null,
                        customer_phone: phone.trim() || null,
                        customer_email: email.trim() || null,
                    });
                    break;
                case "promo":
                    await api.setOrderPromo(order.id, value.trim() || null);
                    break;
                case "transfer":
                    await api.transferTableOrder(order.id, destination);
                    break;
                case "abandon":
                    await api.abandonOrder(order.id, value.trim());
                    break;
            }
            onSaved(destination);
            onClose();
        } catch (error) {
            setError((error as Error).message);
        } finally {
            setIsSubmitting(false);
        }
    };

    return (
        <FormModal
            isOpen
            onOpenChange={(open) => !open && onClose()}
            icon={action === "abandon" ? Trash01 : Edit01}
            title={title}
            description={action === "abandon" ? "Abandoning the order will free the table." : undefined}
            submitLabel={action === "transfer" || action === "abandon" ? title : "Save"}
            isSubmitting={isSubmitting}
            isSubmitDisabled={invalid}
            error={error}
            onSubmit={submit}
        >
            {action === "customer" && (
                <div className="flex flex-col gap-3">
                    <Input label="Name (optional)" value={name} onChange={setName} />
                    <Input label="Phone (optional)" type="tel" value={phone} onChange={setPhone} />
                    <Input label="Email (optional)" type="email" value={email} onChange={setEmail} />
                </div>
            )}
            {action === "promo" && <Input label="Code" hint="Clear the code to remove the discount." value={value} onChange={setValue} />}
            {action === "transfer" && (
                <Input label="Destination table" inputMode="numeric" hint={`Choose a free table from 1 to ${tableCount}.`} value={value} onChange={setValue} />
            )}
            {action === "abandon" && <Input isRequired label="Reason" value={value} onChange={setValue} />}
        </FormModal>
    );
};

const TableOrderEditor = ({ restaurantId, table }: { restaurantId: number; table: number }) => {
    const navigate = useNavigate();
    const [searchParams, setSearchParams] = useSearchParams();
    const savedOrderId = searchParams.get("order");
    const backHref = `/restaurants/${restaurantId}/tables`;

    const restaurant = useAsync(() => api.getRestaurant(restaurantId), [restaurantId]);
    const menu = useAsync(async () => {
        const menus = await api.listRestaurantMenus(restaurantId);
        return (await Promise.all(menus.map((m) => api.getMenu(m.id)))).flatMap((m) => m.items);
    }, [restaurantId]);
    const active = useAsync(async () => {
        const order = savedOrderId ? await api.getTableOrder(Number(savedOrderId)) : await api.getCurrentTableOrder(restaurantId, table);
        if (!order) return null;
        if (order.type !== "dine_in" || order.restaurant_id !== restaurantId || order.table_number !== table) {
            throw new Error("Order not found for this table");
        }
        return { order, bill: await api.getOrderBilling(order.id) };
    }, [restaurantId, table, savedOrderId]);

    const [draft, setDraft] = useState<DraftLine[]>([]);
    const [query, setQuery] = useState("");
    const [isSending, setIsSending] = useState(false);
    const [sendError, setSendError] = useState<string>();
    const [removing, setRemoving] = useState<OrderLine>();
    const [isPaying, setIsPaying] = useState(false);
    const [isCheckingOut, setIsCheckingOut] = useState(false);
    const [action, setAction] = useState<OrderAction>();

    const order = active.data?.order;
    const bill = active.data?.bill;
    const r = restaurant.data;
    const isKnownTable = !!r && (Boolean(order) || (Number.isInteger(table) && table >= 1 && table <= r.table_count));
    const canEdit = !!order && bill?.status === "in_progress" && !active.isLoading && !active.error && !restaurant.error;
    const canAdd = isKnownTable && !active.isLoading && !active.error && !restaurant.error && (!order || canEdit);
    const names = useMemo(() => new Map(menu.data?.map((item) => [item.id, item.name])), [menu.data]);
    const missingNamesOrderId = !menu.isLoading && order?.items.some((item) => !names.has(item.menu_item_id)) ? order.id : undefined;
    const historicalNames = useAsync(
        async () => missingNamesOrderId === undefined ? undefined : api.getOrderItemNames(missingNamesOrderId),
        [missingNamesOrderId],
    );
    const itemName = (id: number) => names.get(id) ?? historicalNames.data?.[id] ?? `Item #${id}`;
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

    const change = (item: MenuItem, portion: string, by: number) => {
        if (isSending || isCheckingOut || !canAdd) return;
        setDraft((lines) => {
            const isLine = (l: DraftLine) => l.item.id === item.id && l.portion === portion;
            if (!lines.some(isLine)) return by > 0 ? [...lines, { item, portion, quantity: by }] : lines;
            return lines.map((l) => (isLine(l) ? { ...l, quantity: l.quantity + by } : l)).filter((l) => l.quantity > 0);
        });
    };

    const draftTotal = fromPaise(draft.reduce((sum, l) => sum + toPaise(l.item.prices[l.portion]) * l.quantity, 0));
    const draftCount = draft.reduce((n, l) => n + l.quantity, 0);

    const send = async () => {
        if (!canAdd || isSending || isCheckingOut || !draft.length) return;
        setIsSending(true);
        setSendError(undefined);
        try {
            await api.submitTableDraft(
                restaurantId,
                table,
                order?.id ?? null,
                draft.map((l) => ({ menu_item_id: l.item.id, portion: l.portion, quantity: l.quantity })),
                (count) => setDraft((lines) => lines.slice(count)),
            );
        } catch (err) {
            setSendError((err as Error).message);
        } finally {
            await active.reload();
            setIsSending(false);
        }
    };

    const showSavedOrder = (id: number) => {
        if (savedOrderId === String(id)) void active.reload();
        else setSearchParams({ order: String(id) }, { replace: true });
    };

    const checkout = async () => {
        if (!canEdit || !order || !bill || !order.items.length || draft.length || isCheckingOut) return;
        setIsCheckingOut(true);
        setSendError(undefined);
        try {
            await api.checkoutOrder(order.id, { order_total: bill.total, amount_due: bill.amount_due });
            showSavedOrder(order.id);
        } catch (err) {
            setSendError((err as Error).message);
            await active.reload();
        } finally {
            setIsCheckingOut(false);
        }
    };

    if (order && bill?.settled) {
        return <Receipt order={order} bill={bill} itemName={itemName} backHref={backHref} />;
    }

    const error = restaurant.error ?? menu.error ?? active.error;

    return (
        <>
            <Button href={backHref} color="link-gray" size="sm" iconLeading={ArrowLeft} className="mb-6">
                All tables
            </Button>
            <PageHeader
                title={r && !isKnownTable && !active.isLoading ? "Table not found" : `Table ${table}`}
                description={r && (order ? `${r.name} · Order #${order.id}` : r.name)}
            />
            {error && (
                <div className="mb-6">
                    <ErrorBanner error={error} onRetry={() => void Promise.all([restaurant.reload(), menu.reload(), active.reload()])} />
                </div>
            )}

            {isKnownTable && (
                <div className={canAdd ? "grid grid-cols-1 items-start gap-6 max-lg:pb-20 lg:grid-cols-5" : "mx-auto max-w-2xl"}>
                    {/* Menu */}
                    {canAdd && (
                        <section aria-label="Menu" className="flex min-w-0 flex-col gap-5 lg:col-span-3">
                            <Input size="sm" icon={SearchLg} placeholder="Search items" aria-label="Search items" value={query} onChange={setQuery} />
                            {groups.length === 0 && (
                                <p className="rounded-xl bg-primary px-4 py-10 text-center text-sm text-tertiary ring-1 ring-secondary">
                                    {menu.isLoading
                                        ? "Loading menu…"
                                        : query
                                          ? `Nothing matches “${query}”.`
                                          : "This restaurant has no menu items yet. Ask an admin to assign a menu."}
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
                                                            isDisabled={isSending || isCheckingOut}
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
                    )}

                    {/* Bill */}
                    <section
                        id="bill"
                        aria-label="Bill"
                        className="flex scroll-mt-28 flex-col gap-4 rounded-xl bg-primary p-5 shadow-xs ring-1 ring-secondary lg:sticky lg:top-6 lg:col-span-2"
                    >
                        {draft.length > 0 && canAdd && (
                            <div className="flex flex-col gap-3 rounded-lg bg-secondary p-3">
                                <h2 className="text-sm font-semibold text-secondary">New items</h2>
                                <ul className="flex flex-col gap-2">
                                    {draft.map((l) => (
                                        <li key={`${l.item.id}-${l.portion}`} className="flex items-center justify-between gap-2 text-sm">
                                            <span className="min-w-0 text-primary">
                                                {l.item.name} <span className="text-tertiary">{portionName(l.portion)}</span>
                                            </span>
                                            <span className="flex shrink-0 items-center gap-1">
                                                <ButtonUtility
                                                    size="xs"
                                                    color="secondary"
                                                    icon={Minus}
                                                    tooltip="One less"
                                                    isDisabled={isSending}
                                                    onClick={() => change(l.item, l.portion, -1)}
                                                />
                                                <span className="w-7 text-center font-semibold text-primary tabular-nums">{l.quantity}</span>
                                                <ButtonUtility
                                                    size="xs"
                                                    color="secondary"
                                                    icon={Plus}
                                                    tooltip="One more"
                                                    isDisabled={isSending}
                                                    onClick={() => change(l.item, l.portion, 1)}
                                                />
                                            </span>
                                        </li>
                                    ))}
                                </ul>
                                <Button size="md" isLoading={isSending} showTextWhileLoading onClick={() => void send()}>
                                    {`${order ? "Add items" : "Start order"} · ${formatRupees(draftTotal)}`}
                                </Button>
                            </div>
                        )}

                        <InlineError message={sendError} />
                        <h2 className="text-md font-semibold text-primary">Order</h2>
                        {order && bill ? (
                            <>
                                {bill.status === "checked_out" && <p className="text-sm font-medium text-secondary">Checked out · Awaiting payment</p>}
                                {bill.status === "abandoned" && <p className="text-sm text-tertiary">Abandoned · {order.abandonment_reason}</p>}
                                {[order.customer_name, order.customer_phone, order.customer_email].some(Boolean) && (
                                    <p className="text-sm text-tertiary">
                                        {[order.customer_name, order.customer_phone, order.customer_email].filter(Boolean).join(" · ")}
                                    </p>
                                )}
                                <ul className="divide-y divide-secondary">
                                    {order.items.map((i) => (
                                        <li key={i.id} className="flex items-center gap-3 py-2.5 text-sm">
                                            <div className="min-w-0 flex-1">
                                                <p className="text-primary">
                                                    {itemName(i.menu_item_id)} <span className="text-tertiary">{portionName(i.portion)}</span>
                                                </p>
                                                <p className="text-tertiary tabular-nums">
                                                    {i.quantity} × {formatRupees(i.unit_price)}
                                                </p>
                                            </div>
                                            <span className="font-medium text-primary tabular-nums">{formatRupees(lineTotal(i))}</span>
                                            {canEdit && (
                                                <ButtonUtility
                                                    size="xs"
                                                    color="tertiary"
                                                    icon={Trash01}
                                                    tooltip={`Remove ${itemName(i.menu_item_id)}`}
                                                    isDisabled={isSending || isCheckingOut}
                                                    onClick={() => setRemoving(i)}
                                                />
                                            )}
                                        </li>
                                    ))}
                                </ul>
                                {!order.items.length && <p className="text-sm text-tertiary">This order has no items.</p>}
                                <BillTotals bill={bill} />
                                {canEdit && (
                                    <>
                                        <div className="flex flex-wrap items-center gap-2">
                                            <Button size="sm" color="secondary" isDisabled={isSending || isCheckingOut} onClick={() => setAction("customer")}>
                                                Customer details
                                            </Button>
                                            <Button size="sm" color="secondary" isDisabled={isSending || isCheckingOut} onClick={() => setAction("promo")}>
                                                Promo code
                                            </Button>
                                            <Button
                                                size="sm"
                                                color="secondary"
                                                isDisabled={isSending || isCheckingOut || draft.length > 0 || (r?.table_count ?? 0) < 2}
                                                onClick={() => setAction("transfer")}
                                            >
                                                Transfer table
                                            </Button>
                                            <Button
                                                size="sm"
                                                color="link-destructive"
                                                isDisabled={isSending || isCheckingOut}
                                                onClick={() => setAction("abandon")}
                                            >
                                                Abandon order
                                            </Button>
                                        </div>
                                        <Button
                                            size="lg"
                                            isLoading={isCheckingOut}
                                            isDisabled={isSending || draft.length > 0 || !order.items.length}
                                            onClick={() => void checkout()}
                                        >
                                            Finalize bill
                                        </Button>
                                        {draft.length > 0 && <p className="text-sm text-tertiary">Save or remove the new items before finalizing the bill.</p>}
                                    </>
                                )}
                                {bill.status === "checked_out" && !bill.settled && (
                                    <Button
                                        size="lg"
                                        isDisabled={active.isLoading || !!active.error}
                                        onClick={() => {
                                            if (!savedOrderId) showSavedOrder(order.id);
                                            setIsPaying(true);
                                        }}
                                    >
                                        Record payment
                                    </Button>
                                )}
                            </>
                        ) : (
                            <p className="text-sm text-tertiary">
                                {active.isLoading ? "Loading…" : active.error ? "Table order unavailable." : "Pick items from the menu to start an order."}
                            </p>
                        )}
                    </section>
                </div>
            )}

            {/* On phones the bill is below the menu, so keep it one tap away. */}
            {canAdd && (bill || draft.length > 0) && (
                <div className="fixed inset-x-0 bottom-0 z-30 border-t border-secondary bg-primary p-3 lg:hidden">
                    <Button size="lg" className="w-full" onClick={() => document.getElementById("bill")?.scrollIntoView({ behavior: "smooth" })}>
                        {draft.length > 0
                            ? `Review ${plural(draftCount, "new item")} · ${formatRupees(draftTotal)}`
                            : `View bill · ${formatRupees(bill!.total)}`}
                    </Button>
                </div>
            )}

            {order && removing && bill?.status === "in_progress" && (
                <RemoveItemModal
                    orderId={order.id}
                    item={{ ...removing, name: itemName(removing.menu_item_id) }}
                    onClose={() => setRemoving(undefined)}
                    onRemoved={() => void active.reload()}
                />
            )}
            {order && bill?.status === "checked_out" && !bill.settled && isPaying && (
                <PaymentModal
                    tableNumber={table}
                    bill={bill}
                    onClose={() => setIsPaying(false)}
                    onPaid={() => showSavedOrder(order.id)}
                    onConflict={() => void active.reload()}
                />
            )}
            {order && bill?.status === "in_progress" && action && (
                <OrderActionModal
                    action={action}
                    order={order}
                    bill={bill}
                    tableCount={r?.table_count ?? 0}
                    onClose={() => setAction(undefined)}
                    onSaved={(destination) => {
                        if (action === "transfer") void navigate(`${backHref}/${destination}`, { replace: true });
                        else if (action === "abandon") void navigate(backHref);
                        else void active.reload();
                    }}
                />
            )}
        </>
    );
};
