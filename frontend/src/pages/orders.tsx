import { ChevronRight } from "@untitledui/icons";
import { Link, useSearchParams } from "react-router";
import { Badge } from "@/components/base/badges/badges";
import { Button } from "@/components/base/buttons/button";
import { NativeSelect } from "@/components/base/select/select-native";
import { AccountingReport } from "@/components/billing/accounting-report";
import { CheckoutDetails } from "@/components/billing/checkout-details";
import { ErrorBanner } from "@/components/feedback/error-banner";
import { PageHeader } from "@/components/layout/page-header";
import { api, type OrderListEntry, type OrderStatusFilter, type OrderType } from "@/lib/api";
import { orderEditorPath } from "@/lib/order-links";
import { useAsync } from "@/lib/use-async";
import { useAuth } from "@/providers/auth-provider";

const filters = [
    { label: "All orders", value: undefined },
    { label: "Dine-in", value: "dine_in" },
    { label: "Takeaway", value: "takeaway" },
] as const;

const statusOptions = [
    { label: "All statuses", value: "" },
    { label: "In progress", value: "in_progress" },
    { label: "Awaiting payment", value: "awaiting_payment" },
    { label: "Settled", value: "settled" },
    { label: "Cancelled", value: "abandoned" },
    { label: "Checked out (all)", value: "checked_out" },
] as const;

const parseOrderStatus = (value: string | null): OrderStatusFilter | undefined =>
    statusOptions.find((option) => option.value === value)?.value || undefined;

const orderDate = new Intl.DateTimeFormat(undefined, { dateStyle: "medium", timeStyle: "short" });

const OrderStatusBadge = ({ order }: { order: OrderListEntry }) => {
    if (order.status === "abandoned") return <Badge color="gray" size="sm">Cancelled</Badge>;
    if (order.status === "in_progress") return <Badge color="brand" size="sm">In progress</Badge>;
    if (order.settled) return <Badge color="success" size="sm">Settled</Badge>;
    return <Badge color="warning" size="sm">Awaiting payment</Badge>;
};

const OrdersList = ({ restaurantId, locationLabels, orderType, orderStatus, page, ordersHref, changePage }: {
    restaurantId: number | undefined;
    locationLabels: ReadonlyMap<number, string>;
    orderType: OrderType | undefined;
    orderStatus: OrderStatusFilter | undefined;
    page: number;
    ordersHref: string;
    changePage: (page: number) => void;
}) => {
    const { data, isLoading, error, reload } = useAsync(
        () => api.listOrders(restaurantId, orderType, orderStatus, page),
        [restaurantId, orderType, orderStatus, page],
    );

    if (error) return <ErrorBanner error={error} onRetry={reload} />;
    if (isLoading || !data) return <p role="status" className="text-sm text-tertiary">Loading orders…</p>;

    return (
        <div className="flex flex-col gap-4">
            {data.orders.length === 0 ? (
                <p className="rounded-xl bg-primary p-8 text-center text-sm text-tertiary ring-1 ring-secondary">
                    {page > 1 ? "No more orders." : orderType || orderStatus ? "No orders match these filters." : "No orders yet."}
                </p>
            ) : (
                <ul className="divide-y divide-secondary rounded-xl bg-primary shadow-xs ring-1 ring-secondary">
                    {data.orders.map((order) => (
                        <li key={order.id} className="first:rounded-t-xl last:rounded-b-xl">
                            <Link
                                to={orderEditorPath(order)}
                                state={{ ordersHref }}
                                className="flex items-center gap-3 rounded-[inherit] px-4 py-4 outline-focus-ring hover:bg-primary_hover focus-visible:outline-2 sm:gap-5 sm:px-5"
                            >
                                <div className="min-w-0 flex-1">
                                    <p className="font-semibold text-primary">Invoice #{order.invoice_number}</p>
                                    {restaurantId === undefined && (
                                        <p className="break-words text-sm text-secondary">
                                            {locationLabels.get(order.restaurant_id) ?? `Location #${order.restaurant_id}`}
                                        </p>
                                    )}
                                    <p className="text-sm text-tertiary">
                                        {order.type === "dine_in" ? `Dine-in · ${order.table_name ?? `Table ${order.table_number}`}` : "Takeaway"}
                                    </p>
                                    {order.customer_name && <p className="break-words text-sm text-secondary">{order.customer_name}</p>}
                                    <CheckoutDetails checkout={order} />
                                </div>
                                <div className="flex shrink-0 flex-col items-end gap-1">
                                    <OrderStatusBadge order={order} />
                                    <time dateTime={order.created_at} className="text-xs text-tertiary">
                                        {orderDate.format(new Date(order.created_at))}
                                    </time>
                                </div>
                                <ChevronRight className="size-4 shrink-0 text-fg-quaternary" aria-hidden="true" />
                            </Link>
                        </li>
                    ))}
                </ul>
            )}
            {(page > 1 || data.has_more) && (
                <div className="flex flex-wrap items-center justify-between gap-2">
                    <Button color="secondary" size="sm" isDisabled={page === 1} onClick={() => changePage(page - 1)}>Newer orders</Button>
                    <span className="text-sm text-tertiary">Page {page}</span>
                    <Button color="secondary" size="sm" isDisabled={!data.has_more} onClick={() => changePage(page + 1)}>Older orders</Button>
                </div>
            )}
        </div>
    );
};

export const Orders = () => {
    const [params, setParams] = useSearchParams();
    const isAdmin = useAuth().user?.role === "admin";
    const restaurants = useAsync(() => api.listRestaurants(true));
    const locations = restaurants.data ?? [];
    const locationLabels = new Map(locations.map((r) => [r.id, `${r.name} · ${r.location}`]));
    const restaurant = locations.find((r) => String(r.id) === params.get("restaurant"));
    const selectedLocation = restaurant ? String(restaurant.id) : "";
    const orderType = filters.find((filter) => filter.value === params.get("type"))?.value;
    const orderStatus = parseOrderStatus(params.get("status"));
    const requestedPage = Number(params.get("page"));
    const page = Number.isSafeInteger(requestedPage) && requestedPage > 0 ? requestedPage : 1;
    const showReport = isAdmin && params.get("view") !== "history" && !orderType && !orderStatus;

    const listParams = (restaurantId: string, type: OrderType | undefined, status: OrderStatusFilter | undefined, page = 1) => {
        const next = new URLSearchParams();
        if (isAdmin) next.set("view", "history");
        if (restaurantId) next.set("restaurant", restaurantId);
        if (type) next.set("type", type);
        if (status) next.set("status", status);
        if (page > 1) next.set("page", String(page));
        return next;
    };
    const currentQuery = listParams(selectedLocation, orderType, orderStatus, page).toString();
    const openReport = () => {
        if (!showReport) setParams(selectedLocation ? { restaurant: selectedLocation } : {});
    };

    return (
        <>
            <PageHeader title={isAdmin ? "Accounting" : "Orders"} />
            {restaurants.error && <ErrorBanner error={restaurants.error} onRetry={restaurants.reload} />}
            {!restaurants.error && !locations.length && (
                <p role="status" className="text-sm text-tertiary">
                    {restaurants.isLoading ? "Loading locations…" : "No restaurant locations available."}
                </p>
            )}
            {!!locations.length && !restaurants.error && (
                <>
                    {isAdmin && (
                        <div className="mb-4 flex flex-wrap gap-2" role="group" aria-label="View">
                            <Button size="sm" color={showReport ? "primary" : "secondary"} aria-pressed={showReport} onClick={openReport}>
                                Invoices and expenses
                            </Button>
                            <Button size="sm" color={showReport ? "secondary" : "primary"} aria-pressed={!showReport} onClick={() => setParams(listParams(selectedLocation, undefined, undefined))}>
                                Order history
                            </Button>
                        </div>
                    )}
                    {showReport ? (
                        <AccountingReport restaurantId={restaurant?.id} locationLabels={locationLabels} />
                    ) : (
                        <>
                            <div className="mb-6 flex flex-wrap items-end gap-4">
                                <NativeSelect
                                    label="Restaurant location"
                                    className="max-w-xs"
                                    size="sm"
                                    value={selectedLocation}
                                    options={[
                                        { label: "All locations", value: "" },
                                        ...Array.from(locationLabels, ([id, label]) => ({ label, value: String(id) })),
                                    ]}
                                    onChange={(event) => setParams(listParams(event.currentTarget.value, orderType, orderStatus))}
                                />
                                <NativeSelect
                                    label="Status"
                                    className="max-w-48"
                                    size="sm"
                                    value={orderStatus ?? ""}
                                    options={[...statusOptions]}
                                    onChange={(event) => setParams(listParams(selectedLocation, orderType, parseOrderStatus(event.currentTarget.value)))}
                                />
                                <div className="flex flex-wrap gap-2" role="group" aria-label="Order type">
                                    {filters.map(({ label, value }) => (
                                        <Button
                                            key={label}
                                            size="sm"
                                            color={value === orderType ? "primary" : "secondary"}
                                            aria-pressed={value === orderType}
                                            onClick={() => setParams(listParams(selectedLocation, value, orderStatus))}
                                        >
                                            {label}
                                        </Button>
                                    ))}
                                </div>
                            </div>
                            <OrdersList
                                key={`${selectedLocation}/${orderType}/${orderStatus}/${page}`}
                                restaurantId={restaurant?.id}
                                locationLabels={locationLabels}
                                orderType={orderType}
                                orderStatus={orderStatus}
                                page={page}
                                ordersHref={currentQuery ? `/orders?${currentQuery}` : "/orders"}
                                changePage={(nextPage) => setParams(listParams(selectedLocation, orderType, orderStatus, nextPage))}
                            />
                        </>
                    )}
                </>
            )}
        </>
    );
};
