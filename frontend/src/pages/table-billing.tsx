import { type ReactNode, useEffect, useMemo, useRef, useState } from "react";
import { ArrowLeft, CheckCircle, Edit01, Minus, Plus, SearchLg, SlashCircle01, Trash01 } from "@untitledui/icons";
import { useLocation, useNavigate, useParams, useSearchParams } from "react-router";
import { Badge } from "@/components/base/badges/badges";
import { Button } from "@/components/base/buttons/button";
import { ButtonUtility } from "@/components/base/buttons/button-utility";
import { Input } from "@/components/base/input/input";
import { InputNumber } from "@/components/base/input/input-number";
import { NativeSelect } from "@/components/base/select/select-native";
import { BluetoothReceiptButton } from "@/components/billing/bluetooth-receipt-button";
import { CheckoutDetails } from "@/components/billing/checkout-details";
import { BillChargesModal } from "@/components/billing/bill-charges-modal";
import { PaymentModal } from "@/components/billing/payment-modal";
import { PromoCodePicker } from "@/components/billing/promo-code-picker";
import { RemoveItemModal } from "@/components/billing/remove-item-modal";
import { UpiReference } from "@/components/billing/upi-reference";
import { ErrorBanner, InlineError } from "@/components/feedback/error-banner";
import { FormModal } from "@/components/feedback/form-modal";
import { PageHeader } from "@/components/layout/page-header";
import { ApiError, type Order, type OrderBilling, type OrderLine, type RestaurantMenuItem, type TableLayout, api } from "@/lib/api";
import { formatRupees, fromPaise, plural, toPaise } from "@/lib/format";
import { type OrderItemSummary, summarizeOrderItems } from "@/lib/order-items";
import { tableLabel, tableNumbers, tableOptionLabel } from "@/lib/tables";
import { useAsync } from "@/lib/use-async";
import { cx } from "@/utils/cx";
import { TakeawayOrderLookup } from "./takeaway-orders";
import { PendingTakeawayOrders } from "./pending-takeaway-orders";

/** An item picked but not yet sent to the bill. */
interface DraftLine {
    item: RestaurantMenuItem;
    portion: string;
    quantity: number;
}

const portionName = (portion: string) => (portion === "standard" ? "" : portion);
const ALL_MENUS = 0;
/** How often the billing screen picks up stock changes made elsewhere. */
const STOCK_REFRESH_MS = 30_000;
const lineTotal = (item: OrderItemSummary) => fromPaise(toPaise(item.unitPrice) * item.quantity);
const paymentLabels = { card: "Card", upi: "UPI", cash: "Cash" };

const invoiceLabel = (order: Order, layout?: TableLayout) =>
    `${order.table_number === null ? "Takeaway" : tableLabel(order.table_number, layout)} · Invoice #${order.invoice_number}`;

const FinalizedInvoice = ({ order, items, bill, itemName, restaurantName, label, backHref, backLabel, onUpdate, paymentAction }: {
    order: Order;
    items: OrderItemSummary[];
    bill: OrderBilling;
    itemName: (id: number) => string;
    restaurantName?: string;
    label: string;
    backHref: string;
    backLabel: string;
    onUpdate: () => Promise<void>;
    paymentAction?: ReactNode;
}) => {
    const receipt = useRef<HTMLElement>(null);
    return (
        <section ref={receipt} aria-label={bill.settled ? "Receipt" : "Bill"} className="receipt-print mx-auto flex max-w-md flex-col gap-5 rounded-2xl bg-primary p-6 shadow-xs ring-1 ring-secondary">
            <div data-thermal-header className="flex flex-col items-center gap-2 text-center">
                {bill.settled && <CheckCircle className="receipt-screen-only size-10 text-fg-success-primary" aria-hidden="true" />}
                {restaurantName && <p className="font-semibold text-primary">{restaurantName}</p>}
                <h1 className={cx("text-xl font-semibold text-primary", (!bill.settled || bill.payments.length > 0) && "receipt-screen-only")}>
                    {bill.payments.length ? `${formatRupees(bill.amount_due)} received` : bill.settled ? "Order settled" : "Awaiting payment"}
                </h1>
                {bill.settled && (
                    <p className={cx("text-sm text-tertiary", bill.payments.length > 0 && "receipt-screen-only")}>
                        {bill.payments.length ? bill.payments.map((payment) => `${paymentLabels[payment.method]}: ${formatRupees(payment.amount)}`).join(" · ") : "Zero balance"}
                    </p>
                )}
                <p className="text-sm text-tertiary">{label}</p>
                <CheckoutDetails checkout={bill} separateLines />
                {order.customer_name && <p className="text-sm text-tertiary">{order.customer_name}</p>}
                {(order.customer_phone || order.customer_email) && (
                    <p className="receipt-screen-only text-sm text-tertiary">{[order.customer_phone, order.customer_email].filter(Boolean).join(" · ")}</p>
                )}
            </div>
            <ul data-thermal-items className="divide-y divide-secondary border-y border-secondary">
                {items.map((item) => (
                    <li key={item.key} className="flex justify-between gap-3 py-2 text-sm">
                        <div className="min-w-0 text-secondary">
                            <p>{itemName(item.menuItemId)} <span className="text-tertiary">{portionName(item.portion)}</span></p>
                            <p className="text-tertiary tabular-nums">{item.quantity} × {formatRupees(item.unitPrice)}</p>
                        </div>
                        <span className="text-primary tabular-nums">{formatRupees(lineTotal(item))}</span>
                    </li>
                ))}
            </ul>
            <BillTotals bill={bill} isTakeaway={order.type === "takeaway"} />
            {bill.payments.filter((payment) => payment.method === "upi").map((payment) => (
                <div key={order.id} className="receipt-screen-only">
                    <UpiReference
                        orderId={order.id} invoiceNumber={order.invoice_number}
                        reference={payment.upi_reference} review={bill.upi_reference_request} onChange={onUpdate}
                    />
                </div>
            ))}
            <div className="receipt-screen-only flex flex-col gap-3">
                <Button size="lg" onClick={() => window.print()}>{bill.settled ? "Print receipt" : "Print bill"}</Button>
                <BluetoothReceiptButton receipt={receipt} />
                {paymentAction}
                <Button size="lg" color="secondary" href={backHref}>{backLabel}</Button>
            </div>
        </section>
    );
};

const BillTotals = ({ bill, isTakeaway }: { bill: OrderBilling; isTakeaway: boolean }) => (
    <dl data-thermal-totals className="flex flex-col gap-2 border-t border-secondary pt-4 text-sm tabular-nums">
        <div className="flex justify-between text-secondary">
            <dt>Subtotal</dt>
            <dd>{formatRupees(bill.total)}</dd>
        </div>
        {bill.promo_code && bill.promo_ineligibility_reason && (
            <div role="status" className="flex flex-col gap-1 text-warning-primary [overflow-wrap:anywhere]">
                <dt>Promo inactive · {bill.promo_code}</dt>
                <dd>{bill.promo_ineligibility_reason}</dd>
            </div>
        )}
        {bill.promo_code && !bill.promo_ineligibility_reason && bill.discount !== "0.00" && (
            <div className="flex justify-between text-secondary">
                <dt>Discount · {bill.promo_code}</dt>
                <dd>−{formatRupees(bill.discount)}</dd>
            </div>
        )}
        {bill.packaging_charge && bill.packaging_charge !== "0.00" && (
            <div className="flex justify-between text-secondary">
                <dt>Packaging charges</dt>
                <dd>{formatRupees(bill.packaging_charge)}</dd>
            </div>
        )}
        {isTakeaway && bill.delivery_charge && bill.delivery_charge !== "0.00" && (
            <div className="flex justify-between text-secondary">
                <dt>Delivery charges</dt>
                <dd>{formatRupees(bill.delivery_charge)}</dd>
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
    return <OrderEditor key={`${restaurantId}/table/${table}`} restaurantId={restaurantId} target={{ table }} />;
};

export const TakeawayBilling = () => {
    const params = useParams();
    const restaurantId = Number(params.restaurantId);
    return <OrderEditor key={`${restaurantId}/takeaway/${params.orderId ?? "new"}`} restaurantId={restaurantId} target={{ takeawayOrderId: params.orderId }} />;
};

type OrderAction = "customer" | "promo" | "transfer" | "abandon";

const actionTitles = {
    customer: "Customer details",
    promo: "Promo code",
    transfer: "Transfer table",
    abandon: "Cancel order",
} as const;

const OrderActionModal = ({
    action,
    order,
    bill,
    layout,
    reloadLayout,
    onClose,
    onSaved,
}: {
    action: OrderAction;
    order: Order;
    bill: OrderBilling;
    layout?: TableLayout;
    reloadLayout: () => Promise<void>;
    onClose: () => void;
    onSaved: (destination: number) => void;
}) => {
    const [name, setName] = useState(order.customer_name ?? "");
    const [phone, setPhone] = useState(order.customer_phone ?? "");
    const [email, setEmail] = useState(order.customer_email ?? "");
    const [value, setValue] = useState(action === "promo" ? (bill.promo_code ?? "") : "");
    const [isSubmitting, setIsSubmitting] = useState(false);
    const [error, setError] = useState<string>();
    const current = useAsync(
        async () => action === "transfer" ? api.listCurrentTableOrders(order.restaurant_id) : undefined,
        [action, order.restaurant_id],
    );
    const occupied = new Set(current.data?.map((bill) => bill.table_number));
    const destinations = action === "transfer" ? tableNumbers(layout).filter((number) => number !== order.table_number) : [];
    const destination = Number(value);
    const title = actionTitles[action];
    const validDestination = !!current.data && !current.isLoading && !current.error && destinations.includes(destination) && !occupied.has(destination);
    const invalid = action === "transfer" ? !validDestination : action === "abandon" && !value.trim();

    const submit = async () => {
        if (invalid || isSubmitting) return;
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
            if (action === "transfer") void Promise.all([current.reload(), reloadLayout()]);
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
            description={action === "abandon" && order.type === "dine_in" ? "Cancelling the order will free the table." : undefined}
            submitLabel={action === "transfer" || action === "abandon" ? title : "Save"}
            dismissLabel={action === "abandon" ? "Keep order" : undefined}
            isDestructive={action === "abandon"}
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
            {action === "promo" && <PromoCodePicker orderId={order.id} value={value} isDisabled={isSubmitting} onChange={setValue} />}
            {action === "transfer" && (
                <>
                    <NativeSelect
                        label="Destination table"
                        value={value}
                        disabled={current.isLoading || !!current.error || isSubmitting}
                        options={[
                            { label: current.isLoading ? "Loading tables…" : "Choose a free table", value: "" },
                            ...destinations.map((number) => ({
                                label: `${tableOptionLabel(number, layout)}${occupied.has(number) ? " · Occupied" : ""}`,
                                value: String(number),
                                disabled: occupied.has(number),
                            })),
                        ]}
                        onChange={(event) => setValue(event.currentTarget.value)}
                    />
                    {current.error && <ErrorBanner error={current.error} onRetry={current.reload} />}
                </>
            )}
            {action === "abandon" && <Input isRequired label="Reason" value={value} onChange={setValue} />}
        </FormModal>
    );
};

const OrderQuantityModal = ({
    orderId,
    item,
    itemName,
    onClose,
    onSaved,
}: {
    orderId: number;
    item: OrderLine;
    itemName: string;
    onClose: () => void;
    onSaved: () => void;
}) => {
    const [quantity, setQuantity] = useState(item.quantity);
    const [isSubmitting, setIsSubmitting] = useState(false);
    const [error, setError] = useState<string>();
    const canSave = Number.isSafeInteger(quantity) && quantity > 0 && quantity !== item.quantity;

    const save = async () => {
        if (!canSave || isSubmitting) return;
        setIsSubmitting(true);
        setError(undefined);
        try {
            await api.updateOrderQuantity(orderId, item.id, quantity);
            onSaved();
            onClose();
        } catch (err) {
            setError((err as Error).message);
        } finally {
            setIsSubmitting(false);
        }
    };

    return (
        <FormModal
            isOpen
            onOpenChange={(open) => !open && !isSubmitting && onClose()}
            icon={Edit01}
            title="Change quantity"
            description={[itemName, portionName(item.portion)].filter(Boolean).join(" · ")}
            submitLabel="Save quantity"
            isSubmitting={isSubmitting}
            isSubmitDisabled={!canSave}
            error={error}
            onSubmit={() => void save()}
        >
            <InputNumber label="Quantity" minValue={1} step={1} value={quantity} onChange={setQuantity} isDisabled={isSubmitting} />
        </FormModal>
    );
};

type OrderTarget = { table: number; takeawayOrderId?: never } | { takeawayOrderId: string | undefined; table?: never };

const OrderEditor = ({ restaurantId, target }: { restaurantId: number; target: OrderTarget }) => {
    const navigate = useNavigate();
    const location = useLocation();
    const [searchParams, setSearchParams] = useSearchParams();
    const { table, takeawayOrderId } = target;
    const isTakeaway = table === undefined;
    const isNewTakeaway = isTakeaway && takeawayOrderId === undefined;
    const savedOrderId = isTakeaway ? null : searchParams.get("order");
    const isSavedOrder = Boolean(takeawayOrderId ?? savedOrderId);
    const backHref = `/restaurants/${restaurantId}/${isTakeaway ? "takeaway" : "tables"}`;
    const ordersHref: unknown = location.state?.ordersHref;
    const fromOrders = typeof ordersHref === "string" && (ordersHref === "/orders" || ordersHref.startsWith("/orders?"));
    const restaurant = useAsync(() => api.getRestaurant(restaurantId, isSavedOrder), [restaurantId, isSavedOrder]);
    const tableLayout = useAsync(
        async () => table === undefined ? undefined : api.getTableLayout(restaurantId, isSavedOrder),
        [restaurantId, table, isSavedOrder],
    );
    const menu = useAsync(async () => {
        try {
            return await api.listRestaurantMenuItems(restaurantId);
        } catch (error) {
            // A saved order can still be opened after its restaurant leaves the active catalog.
            if (isSavedOrder && error instanceof ApiError && error.status === 404) return null;
            throw error;
        }
    }, [restaurantId, isSavedOrder]);
    useEffect(() => {
        const timer = setInterval(() => void Promise.all([menu.reload(), tableLayout.reload()]), STOCK_REFRESH_MS);
        return () => clearInterval(timer);
    }, [menu.reload, tableLayout.reload]);
    const [stockChanging, setStockChanging] = useState<number>();
    const active = useAsync(async () => {
        if (table === undefined) {
            if (takeawayOrderId === undefined) return null;
            const id = Number(takeawayOrderId);
            if (!/^\d+$/.test(takeawayOrderId) || !Number.isSafeInteger(id) || id < 1) throw new Error("Takeaway order not found.");
        }
        const orderId = takeawayOrderId ?? savedOrderId;
        const order = orderId ? await api.getOrder(Number(orderId)) : table === undefined ? null : await api.getCurrentTableOrder(restaurantId, table);
        if (!order) return null;
        if (
            order.restaurant_id !== restaurantId ||
            (table === undefined ? order.type !== "takeaway" : order.type !== "dine_in" || order.table_number !== table)
        ) {
            throw new Error("Order not found");
        }
        return { order, bill: await api.getOrderBilling(order.id) };
    }, [restaurantId, table, takeawayOrderId, savedOrderId]);

    const [draft, setDraft] = useState<DraftLine[]>([]);
    const [query, setQuery] = useState("");
    const [customerName, setCustomerName] = useState("");
    const [customerPhone, setCustomerPhone] = useState("");
    const [customerEmail, setCustomerEmail] = useState("");
    const [isFinding, setIsFinding] = useState(false);
    const [menuFilter, setMenuFilter] = useState(ALL_MENUS);
    const [isSending, setIsSending] = useState(false);
    const [sendError, setSendError] = useState<string>();
    const [removing, setRemoving] = useState<OrderLine>();
    const [editingQuantity, setEditingQuantity] = useState<OrderLine>();
    const [isPaying, setIsPaying] = useState(false);
    const [isCheckingOut, setIsCheckingOut] = useState(false);
    const [isEditingCharges, setIsEditingCharges] = useState(false);
    const [action, setAction] = useState<OrderAction>();

    const order = active.data?.order;
    const bill = active.data?.bill;
    const fromArchivedRestaurant = !!order && menu.data === null;
    const returnHref = fromOrders ? ordersHref : fromArchivedRestaurant ? "/orders" : isNewTakeaway ? `/restaurants/${restaurantId}/tables` : backHref;
    const backLabel = fromOrders || fromArchivedRestaurant ? "Back to orders" : isTakeaway && !isNewTakeaway ? "Takeaway orders" : "All tables";
    const orderItems = summarizeOrderItems(order?.items ?? []);
    const r = restaurant.data;
    const configuredTable = table !== undefined && Number.isInteger(table) &&
        tableLayout.data?.ranges.some(([first, last]) => first <= table && table <= last);
    const isKnownOrderContext = !!r && (!!order || isNewTakeaway || configuredTable);
    const canEdit = !!order && bill?.status === "in_progress" && !active.isLoading && !active.error && !restaurant.error;
    const canAdd = isKnownOrderContext && !active.isLoading && !active.error && !restaurant.error && (!order || canEdit);
    const names = useMemo(() => new Map(menu.data?.map((item) => [item.id, item.name])), [menu.data]);
    const missingNamesOrderId = !menu.isLoading && order?.items.some((item) => !names.has(item.menu_item_id)) ? order.id : undefined;
    const historicalNames = useAsync(
        async () => (missingNamesOrderId === undefined ? undefined : api.getOrderItemNames(missingNamesOrderId)),
        [missingNamesOrderId],
    );
    const itemName = (id: number) => names.get(id) ?? historicalNames.data?.[id] ?? `Item #${id}`;
    // Menus in the order the restaurant's items arrive (by menu), with how many items each has.
    const menus = useMemo(() => {
        const byId = new Map<number, { id: number; name: string; count: number }>();
        for (const item of menu.data ?? []) {
            if (item.menu_id === null) continue;
            const entry = byId.get(item.menu_id) ?? { id: item.menu_id, name: item.menu_name, count: 0 };
            entry.count += 1;
            byId.set(item.menu_id, entry);
        }
        return [...byId.values()];
    }, [menu.data]);
    const hasSeveralMenus = menus.length > 1;
    const shownMenu = menus.some((m) => m.id === menuFilter) ? menuFilter : ALL_MENUS;
    const groups = useMemo(() => {
        const q = query.trim().toLowerCase();
        const byCategory = new Map<string, { key: string; category: string; menuName: string; items: RestaurantMenuItem[] }>();
        for (const item of menu.data ?? []) {
            if (shownMenu !== ALL_MENUS && item.menu_id !== shownMenu) continue;
            if (q && ![item.name, item.category, hasSeveralMenus ? item.menu_name : ""].some((text) => text.toLowerCase().includes(q))) continue;
            // Keep each menu's categories apart, so two menus' "Starters" are not mixed together.
            const key = `${hasSeveralMenus ? item.menu_id : ""}:${item.category.toLowerCase()}`;
            const group = byCategory.get(key) ?? { key, category: item.category, menuName: item.menu_name, items: [] };
            group.items.push(item);
            byCategory.set(key, group);
        }
        return [...byCategory.values()];
    }, [menu.data, query, shownMenu, hasSeveralMenus]);

    const current = useMemo(() => new Map(menu.data?.map((item) => [item.id, item])), [menu.data]);
    // Draft lines whose item ran out (or stopped being sold) after it was picked.
    const unavailableDraft = draft.filter((l) => current.get(l.item.id)?.status !== "available");

    const markStock = async (item: RestaurantMenuItem, status: "available" | "out_of_stock") => {
        if (stockChanging !== undefined) return;
        setStockChanging(item.id);
        setSendError(undefined);
        try {
            await api.setRestaurantItemStatus(restaurantId, item.id, status);
            await menu.reload();
        } catch (err) {
            setSendError((err as Error).message);
        } finally {
            setStockChanging(undefined);
        }
    };

    const change = (item: RestaurantMenuItem, portion: string, by: number) => {
        if (isSending || isFinding || isCheckingOut || !canAdd) return;
        if (by > 0 && current.get(item.id)?.status !== "available") return;
        setDraft((lines) => {
            const isLine = (l: DraftLine) => l.item.id === item.id && l.portion === portion;
            if (!lines.some(isLine)) return by > 0 ? [...lines, { item, portion, quantity: by }] : lines;
            return lines.map((l) => (isLine(l) ? { ...l, quantity: l.quantity + by } : l)).filter((l) => l.quantity > 0);
        });
    };

    const draftTotal = fromPaise(draft.reduce((sum, l) => sum + toPaise(l.item.prices[l.portion]) * l.quantity, 0));
    const draftCount = draft.reduce((n, l) => n + l.quantity, 0);

    const send = async () => {
        if (!canAdd || isSending || isFinding || isCheckingOut || !draft.length || unavailableDraft.length) return;
        setIsSending(true);
        setSendError(undefined);
        try {
            const items = draft.map((l) => ({ menu_item_id: l.item.id, portion: l.portion, quantity: l.quantity }));
            const onSaved = (count: number) => setDraft((lines) => lines.slice(count));
            if (order) await api.addOrderItems(order.id, items, onSaved);
            else if (table !== undefined) await api.submitTableDraft(restaurantId, table, null, items, onSaved);
            else if (isNewTakeaway) {
                const saved = await api.createTakeawayOrder(restaurantId, {
                    items,
                    customer_name: customerName.trim() || null,
                    customer_phone: customerPhone.trim() || null,
                    customer_email: customerEmail.trim() || null,
                });
                void navigate(`${backHref}/${saved.id}`);
            }
        } catch (err) {
            setSendError((err as Error).message);
        } finally {
            if (!isNewTakeaway) await active.reload();
            setIsSending(false);
        }
    };

    const showSavedOrder = (id: number) => {
        if (isTakeaway || savedOrderId === String(id)) void active.reload();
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

    const entryActions = (entry: OrderLine, label: string) => (
        <div className="flex shrink-0 gap-1">
            <ButtonUtility
                size="xs"
                color="tertiary"
                icon={Edit01}
                tooltip={`Change quantity of ${label}`}
                isDisabled={isSending || isCheckingOut}
                onClick={() => setEditingQuantity(entry)}
            />
            <ButtonUtility
                size="xs"
                color="tertiary"
                icon={Trash01}
                tooltip={`Remove ${label}`}
                isDisabled={isSending || isCheckingOut}
                onClick={() => setRemoving(entry)}
            />
        </div>
    );

    const error = restaurant.error ?? menu.error ?? active.error ?? tableLayout.error;

    if (order && bill?.status === "checked_out") {
        if ((!r && restaurant.isLoading) || (menu.data === undefined && menu.isLoading) ||
            (table !== undefined && !tableLayout.data && tableLayout.isLoading) ||
            (missingNamesOrderId !== undefined && !historicalNames.data && historicalNames.isLoading)) {
            return <p role="status">Loading invoice…</p>;
        }

        const label = invoiceLabel(order, tableLayout.data);
        const invoiceError = error ?? historicalNames.error;
        return (
            <>
                {invoiceError && (
                    <div className="mb-6">
                        <ErrorBanner error={invoiceError} onRetry={() => void Promise.all([
                            restaurant.reload(), menu.reload(), active.reload(), tableLayout.reload(), historicalNames.reload(),
                        ])} />
                    </div>
                )}
                <FinalizedInvoice
                    order={order}
                    items={orderItems}
                    bill={bill}
                    itemName={itemName}
                    restaurantName={r?.name}
                    label={label}
                    backHref={returnHref}
                    backLabel={backLabel}
                    onUpdate={active.reload}
                    paymentAction={!bill.settled && (
                        <Button
                            size="lg"
                            color="secondary"
                            isDisabled={active.isLoading || !!active.error}
                            onClick={() => {
                                if (!isTakeaway && !savedOrderId) showSavedOrder(order.id);
                                setIsPaying(true);
                            }}
                        >
                            Record payment
                        </Button>
                    )}
                />
                {!bill.settled && isPaying && (
                    <PaymentModal
                        orderLabel={label}
                        bill={bill}
                        onClose={() => setIsPaying(false)}
                        onPaid={() => {
                            setDraft([]);
                            setIsPaying(false);
                            void navigate(backHref, { replace: true });
                        }}
                        onConflict={() => void active.reload()}
                    />
                )}
            </>
        );
    }

    return (
        <>
            <Button href={returnHref} color="link-gray" size="sm" iconLeading={ArrowLeft} className="mb-6">
                {backLabel}
            </Button>
            <PageHeader
                title={isTakeaway ? "Takeaway order" : r && tableLayout.data && !isKnownOrderContext && !active.isLoading ? "Table not found" : tableLabel(table!, tableLayout.data)}
                description={r && (order ? `${r.name} · Invoice #${order.invoice_number}` : `${r.name} · ${r.location}`)}
                actions={
                    isNewTakeaway &&
                    r && <TakeawayOrderLookup restaurantId={restaurantId} isDisabled={isSending} isFinding={isFinding} setIsFinding={setIsFinding} />
                }
            />
            {error && (
                <div className="mb-6">
                    <ErrorBanner error={error} onRetry={() => void Promise.all([restaurant.reload(), menu.reload(), active.reload(), tableLayout.reload()])} />
                </div>
            )}

            {isNewTakeaway && r && <PendingTakeawayOrders restaurantId={restaurantId} />}
            {isTakeaway && !isNewTakeaway && active.isLoading && !order && <p role="status" className="text-sm text-tertiary">Loading order…</p>}
            {isKnownOrderContext && (
                <div className={canAdd ? "grid grid-cols-1 items-start gap-6 max-lg:pb-20 lg:grid-cols-5" : "mx-auto max-w-2xl"}>
                    {/* Menu */}
                    {canAdd && (
                        <section aria-label="Menu" className="flex min-w-0 flex-col gap-5 lg:col-span-3">
                            <Input size="sm" icon={SearchLg} placeholder="Search items" aria-label="Search items" value={query} onChange={setQuery} />
                            {hasSeveralMenus && (
                                <div role="group" aria-label="Filter by menu" className="-mx-1 -mt-2 flex gap-1.5 overflow-x-auto px-1 pb-1">
                                    {[{ id: ALL_MENUS, name: "All menus", count: menu.data?.length ?? 0 }, ...menus].map((m) => {
                                        const isActive = shownMenu === m.id;
                                        return (
                                            <button
                                                key={m.id}
                                                type="button"
                                                aria-pressed={isActive}
                                                onClick={() => setMenuFilter(m.id)}
                                                className={cx(
                                                    "flex shrink-0 items-center gap-1.5 rounded-lg px-3 py-1.5 text-sm font-semibold transition duration-100 ease-linear",
                                                    isActive
                                                        ? "bg-primary text-secondary shadow-xs ring-1 ring-primary"
                                                        : "text-quaternary hover:bg-primary_hover hover:text-secondary",
                                                )}
                                            >
                                                {m.name}
                                                <span
                                                    className={cx(
                                                        "rounded-full px-1.5 text-xs",
                                                        isActive ? "bg-brand-secondary text-brand-secondary" : "bg-secondary text-tertiary",
                                                    )}
                                                >
                                                    {m.count}
                                                </span>
                                            </button>
                                        );
                                    })}
                                </div>
                            )}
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
                                <div key={group.key}>
                                    <h2 className="mb-2 flex flex-wrap items-center gap-2 text-sm font-semibold text-secondary">
                                        {group.category}
                                        {hasSeveralMenus && (
                                            <Badge color="gray" size="sm">
                                                {group.menuName}
                                            </Badge>
                                        )}
                                    </h2>
                                    <ul className="divide-y divide-secondary rounded-xl bg-primary shadow-xs ring-1 ring-secondary">
                                        {group.items.map((item) => (
                                            <li key={item.id} className="flex flex-wrap items-center justify-between gap-x-4 gap-y-2 px-4 py-3">
                                                <div className="flex min-w-0 flex-wrap items-center gap-x-2 gap-y-1">
                                                    <p className={cx("text-sm font-medium", item.status === "out_of_stock" ? "text-tertiary" : "text-primary")}>
                                                        {item.name}
                                                    </p>
                                                    {item.status === "out_of_stock" && (
                                                        <span className="text-xs font-semibold text-error-primary">Out of stock</span>
                                                    )}
                                                </div>
                                                <div className="flex flex-wrap items-center gap-2">
                                                    {Object.entries(item.prices).map(([portion, price]) => (
                                                        <Button
                                                            key={portion}
                                                            size="sm"
                                                            color="secondary"
                                                            iconLeading={Plus}
                                                            aria-label={`Add ${item.name} ${portionName(portion)}`.trim()}
                                                            isDisabled={isSending || isFinding || isCheckingOut || item.status === "out_of_stock"}
                                                            onClick={() => change(item, portion, 1)}
                                                        >
                                                            {`${portionName(portion)} ${formatRupees(price)}`.trim()}
                                                        </Button>
                                                    ))}
                                                    {item.status === "out_of_stock" ? (
                                                        <Button
                                                            size="sm"
                                                            color="link-color"
                                                            isDisabled={stockChanging !== undefined}
                                                            onClick={() => void markStock(item, "available")}
                                                        >
                                                            Back in stock
                                                        </Button>
                                                    ) : (
                                                        <ButtonUtility
                                                            size="xs"
                                                            color="tertiary"
                                                            icon={SlashCircle01}
                                                            tooltip={`Mark ${item.name} out of stock`}
                                                            isDisabled={stockChanging !== undefined}
                                                            onClick={() => void markStock(item, "out_of_stock")}
                                                        />
                                                    )}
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
                                                {current.get(l.item.id)?.status !== "available" && (
                                                    <span className="ml-1 text-xs font-semibold text-error-primary">Out of stock</span>
                                                )}
                                            </span>
                                            <span className="flex shrink-0 items-center gap-1">
                                                <ButtonUtility
                                                    size="xs"
                                                    color="secondary"
                                                    icon={Minus}
                                                    tooltip="One less"
                                                    isDisabled={isSending || isFinding}
                                                    onClick={() => change(l.item, l.portion, -1)}
                                                />
                                                <span className="w-7 text-center font-semibold text-primary tabular-nums">{l.quantity}</span>
                                                <ButtonUtility
                                                    size="xs"
                                                    color="secondary"
                                                    icon={Plus}
                                                    tooltip="One more"
                                                    isDisabled={isSending || isFinding}
                                                    onClick={() => change(l.item, l.portion, 1)}
                                                />
                                            </span>
                                        </li>
                                    ))}
                                </ul>
                                {isNewTakeaway && (
                                    <div className="flex flex-col gap-3">
                                        <Input
                                            label="Customer name (optional)"
                                            value={customerName}
                                            onChange={setCustomerName}
                                            isDisabled={isSending || isFinding}
                                        />
                                        <Input
                                            label="Phone (optional)"
                                            type="tel"
                                            value={customerPhone}
                                            onChange={setCustomerPhone}
                                            isDisabled={isSending || isFinding}
                                        />
                                        <Input
                                            label="Email (optional)"
                                            type="email"
                                            value={customerEmail}
                                            onChange={setCustomerEmail}
                                            isDisabled={isSending || isFinding}
                                        />
                                    </div>
                                )}
                                {unavailableDraft.length > 0 && (
                                    <p className="text-sm text-error-primary">
                                        {unavailableDraft.map((l) => l.item.name).join(", ")} ran out. Take {unavailableDraft.length === 1 ? "it" : "them"} out
                                        to continue.
                                    </p>
                                )}
                                <Button
                                    size="md"
                                    isLoading={isSending}
                                    showTextWhileLoading
                                    isDisabled={isFinding || unavailableDraft.length > 0}
                                    onClick={() => void send()}
                                >
                                    {`${order ? "Add items" : "Start order"} · ${formatRupees(draftTotal)}`}
                                </Button>
                            </div>
                        )}

                        <InlineError message={sendError} />
                        <h2 className="text-md font-semibold text-primary">Order summary</h2>
                        {order && bill ? (
                            <>
                                <CheckoutDetails checkout={bill} />
                                {bill.status === "abandoned" && <p className="text-sm text-tertiary">Cancelled · {order.abandonment_reason}</p>}
                                {bill.status === "abandoned" && bill.abandoned_at && (
                                    <p className="text-sm text-tertiary">
                                        Cancelled {bill.abandoned_by && <>by {bill.abandoned_by} · </>}
                                        <time dateTime={bill.abandoned_at}>{new Date(bill.abandoned_at).toLocaleString()}</time>
                                    </p>
                                )}
                                {[order.customer_name, order.customer_phone, order.customer_email].some(Boolean) && (
                                    <p className="text-sm text-tertiary">
                                        {[order.customer_name, order.customer_phone, order.customer_email].filter(Boolean).join(" · ")}
                                    </p>
                                )}
                                <ul key={order.id} className="divide-y divide-secondary">
                                    {orderItems.map((item) => {
                                        const name = itemName(item.menuItemId);
                                        const label = [name, portionName(item.portion)].filter(Boolean).join(" ");
                                        return (
                                            <li key={item.key} className="py-2.5 text-sm">
                                                <div className="flex items-center gap-3">
                                                    <div className="min-w-0 flex-1">
                                                        <p className="text-primary">
                                                            {name} <span className="text-tertiary">{portionName(item.portion)}</span>
                                                        </p>
                                                        <p className="text-tertiary tabular-nums">
                                                            {item.quantity} × {formatRupees(item.unitPrice)}
                                                        </p>
                                                    </div>
                                                    <span className="font-medium text-primary tabular-nums">{formatRupees(lineTotal(item))}</span>
                                                    {canEdit && item.entries.length === 1 && entryActions(item.entries[0], name)}
                                                </div>
                                                {canEdit && item.entries.length > 1 && (
                                                    <details className="mt-1 text-xs text-tertiary">
                                                        <summary
                                                            aria-label={`Manage entries for ${label}`}
                                                            className="w-fit cursor-pointer rounded outline-focus-ring focus-visible:outline-2"
                                                        >
                                                            Manage entries
                                                        </summary>
                                                        <ul className="mt-1 divide-y divide-secondary rounded-md bg-secondary px-2">
                                                            {item.entries.map((entry, index) => (
                                                                <li key={entry.id} className="flex items-center justify-between gap-2 py-1">
                                                                    <span className="tabular-nums">{plural(entry.quantity, "unit")}</span>
                                                                    {entryActions(entry, `entry ${index + 1} for ${label}`)}
                                                                </li>
                                                            ))}
                                                        </ul>
                                                    </details>
                                                )}
                                            </li>
                                        );
                                    })}
                                </ul>
                                {!order.items.length && <p className="text-sm text-tertiary">This order has no items.</p>}
                                <BillTotals bill={bill} isTakeaway={isTakeaway} />
                                {canEdit && (
                                    <>
                                        <div className="flex flex-wrap items-center gap-2">
                                            <Button size="sm" color="secondary" isDisabled={isSending || isCheckingOut} onClick={() => setAction("customer")}>
                                                Customer details
                                            </Button>
                                            <Button size="sm" color="secondary" isDisabled={isSending || isCheckingOut} onClick={() => setAction("promo")}>
                                                Promo code
                                            </Button>
                                            <Button size="sm" color="secondary" isDisabled={isSending || isCheckingOut} onClick={() => setIsEditingCharges(true)}>
                                                Additional charges
                                            </Button>
                                            {!isTakeaway && (
                                                <Button
                                                    size="sm"
                                                    color="secondary"
                                                    isDisabled={isSending || isCheckingOut || draft.length > 0 ||
                                                        !tableLayout.data?.ranges.some(([first, last]) => first !== table || last !== table)}
                                                    onClick={() => setAction("transfer")}
                                                >
                                                    Transfer table
                                                </Button>
                                            )}
                                            <Button
                                                size="sm"
                                                color="link-destructive"
                                                isDisabled={isSending || isCheckingOut}
                                                onClick={() => setAction("abandon")}
                                            >
                                                Cancel order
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
                            : `View bill · ${formatRupees(bill!.amount_due)}`}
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
            {order && editingQuantity && bill?.status === "in_progress" && (
                <OrderQuantityModal
                    orderId={order.id}
                    item={editingQuantity}
                    itemName={itemName(editingQuantity.menu_item_id)}
                    onClose={() => setEditingQuantity(undefined)}
                    onSaved={() => void active.reload()}
                />
            )}
            {order && bill?.status === "in_progress" && action && (
                <OrderActionModal
                    action={action}
                    order={order}
                    bill={bill}
                    layout={tableLayout.data}
                    reloadLayout={tableLayout.reload}
                    onClose={() => setAction(undefined)}
                    onSaved={(destination) => {
                        if (action === "transfer") void navigate(`${backHref}/${destination}`, { replace: true, state: location.state });
                        else if (action === "abandon" && !isTakeaway) void navigate(returnHref);
                        else void active.reload();
                    }}
                />
            )}
            {order && bill?.status === "in_progress" && isEditingCharges && (
                <BillChargesModal
                    orderId={order.id} isTakeaway={order.type === "takeaway"} charges={bill}
                    onClose={() => setIsEditingCharges(false)} onSaved={() => void active.reload()}
                />
            )}
        </>
    );
};
