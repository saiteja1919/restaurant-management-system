import { useEffect, useState } from "react";
import { Link } from "react-router";
import { Button } from "@/components/base/buttons/button";
import { ErrorBanner } from "@/components/feedback/error-banner";
import { api, type OrderStatusFilter } from "@/lib/api";
import { orderEditorPath } from "@/lib/order-links";
import { useAsync } from "@/lib/use-async";

const PendingGroup = ({ restaurantId, status, title }: { restaurantId: number; status: OrderStatusFilter; title: string }) => {
    const [page, setPage] = useState(1);
    const { data, error, isLoading, reload } = useAsync(() => api.listOrders(restaurantId, "takeaway", status, page), [restaurantId, status, page]);

    useEffect(() => {
        const timer = setInterval(() => void reload(), 15_000);
        return () => clearInterval(timer);
    }, [reload]);

    return (
        <div className="min-w-0 flex-1">
            <h3 className="mb-2 text-sm font-semibold text-secondary">{title}</h3>
            {error && <ErrorBanner error={error} onRetry={reload} />}
            {!data && !error && <p role="status" className="text-sm text-tertiary">Loading orders…</p>}
            {data && !error && (
                <>
                    {data.orders.length === 0 ? (
                        <p className="text-sm text-tertiary">{page > 1 ? "No orders on this page." : "No orders."}</p>
                    ) : (
                        <ul className="divide-y divide-secondary rounded-xl bg-primary ring-1 ring-secondary">
                            {data.orders.map((order) => (
                                <li key={order.id}>
                                    <Link to={orderEditorPath(order)} className="block rounded-xl px-4 py-3 outline-focus-ring hover:bg-primary_hover focus-visible:outline-2">
                                        <span className="font-semibold text-primary">Invoice #{order.invoice_number}</span>
                                        {order.customer_name && <span className="ml-2 text-sm text-secondary">{order.customer_name}</span>}
                                    </Link>
                                </li>
                            ))}
                        </ul>
                    )}
                    {(page > 1 || data.has_more) && (
                        <div className="mt-3 flex items-center gap-3">
                            <Button color="secondary" size="sm" isDisabled={page === 1 || isLoading} onClick={() => setPage(page - 1)}>Newer</Button>
                            <span className="text-sm text-tertiary">Page {page}</span>
                            <Button color="secondary" size="sm" isDisabled={!data.has_more || isLoading} onClick={() => setPage(page + 1)}>Older</Button>
                        </div>
                    )}
                </>
            )}
        </div>
    );
};

export const PendingTakeawayOrders = ({ restaurantId }: { restaurantId: number }) => (
    <section aria-labelledby="pending-takeaway-title" className="mb-6 rounded-xl bg-secondary p-4 sm:p-5">
        <h2 id="pending-takeaway-title" className="mb-4 text-md font-semibold text-primary">Pending takeaway orders</h2>
        <div className="flex flex-col gap-5 sm:flex-row">
            <PendingGroup restaurantId={restaurantId} status="in_progress" title="In progress" />
            <PendingGroup restaurantId={restaurantId} status="awaiting_payment" title="Awaiting payment" />
        </div>
    </section>
);
