import { useEffect } from "react";
import { ArrowLeft, Grid01 } from "@untitledui/icons";
import { Link, useParams } from "react-router";
import { EmptyState } from "@/components/application/empty-state/empty-state";
import { Button } from "@/components/base/buttons/button";
import { ErrorBanner } from "@/components/feedback/error-banner";
import { PageHeader } from "@/components/layout/page-header";
import { api } from "@/lib/api";
import { formatRupees, plural } from "@/lib/format";
import { useAsync } from "@/lib/use-async";
import { useAuth } from "@/providers/auth-provider";
import { cx } from "@/utils/cx";

const REFRESH_MS = 15_000;

/** The restaurant's tables. Occupied ones show their running total. */
export const Tables = () => {
    const restaurantId = Number(useParams().restaurantId);
    const isAdmin = useAuth().user?.role === "admin";
    const restaurant = useAsync(() => api.getRestaurant(restaurantId), [restaurantId]);
    const bills = useAsync(() => api.listCurrentTableOrders(restaurantId), [restaurantId]);

    // Other staff may be serving the same room.
    const { reload } = bills;
    useEffect(() => {
        const timer = setInterval(() => void reload(), REFRESH_MS);
        return () => clearInterval(timer);
    }, [reload]);

    const r = restaurant.data;
    const error = restaurant.error ?? bills.error;
    const billByTable = new Map(bills.data?.map((b) => [b.table_number, b]));
    const tables =
        r && bills.data
            ? [
                  ...Array.from({ length: r.table_count }, (_, i) => i + 1),
                  ...bills.data.filter((bill) => bill.table_number > r.table_count).map((bill) => bill.table_number),
              ]
            : [];

    return (
        <>
            <Button href={isAdmin ? `/restaurants/${restaurantId}` : "/"} color="link-gray" size="sm" iconLeading={ArrowLeft} className="mb-6">
                {isAdmin ? "Restaurant details" : "My restaurants"}
            </Button>
            <PageHeader
                title={r?.name ?? (restaurant.error ? "Restaurant" : "Loading…")}
                description={r && (bills.data ? `${r.location} · ${billByTable.size} of ${plural(tables.length, "table")} occupied` : r.location)}
                actions={<Button href={`/restaurants/${restaurantId}/takeaway`}>Takeaway order</Button>}
            />
            {error && (
                <div className="mb-6">
                    <ErrorBanner error={error} onRetry={() => void Promise.all([restaurant.reload(), bills.reload()])} />
                </div>
            )}
            {r && bills.data && tables.length === 0 && (
                <EmptyState size="md">
                    <EmptyState.Header>
                        <EmptyState.FeaturedIcon icon={Grid01} color="gray" theme="modern" />
                    </EmptyState.Header>
                    <EmptyState.Content>
                        <EmptyState.Title>No tables</EmptyState.Title>
                        <EmptyState.Description>An admin can set the number of tables on the restaurant's page.</EmptyState.Description>
                    </EmptyState.Content>
                </EmptyState>
            )}
            {tables.length > 0 && (
                <ul className="grid grid-cols-2 gap-3 sm:grid-cols-3 sm:gap-4 lg:grid-cols-4 xl:grid-cols-5">
                    {tables.map((table) => {
                        const bill = billByTable.get(table);
                        return (
                            <li key={table}>
                                <Link
                                    to={`/restaurants/${restaurantId}/tables/${table}`}
                                    className={cx(
                                        "flex h-28 flex-col justify-between rounded-xl p-4 shadow-xs ring-1 outline-focus-ring transition duration-100 ease-linear focus-visible:outline-2",
                                        bill ? "bg-brand-primary ring-brand" : "bg-primary ring-secondary hover:ring-primary",
                                    )}
                                >
                                    <div className="flex items-center justify-between gap-2">
                                        <span className="text-md font-semibold text-primary">Table {table}</span>
                                        <span aria-hidden="true" className={cx("size-2.5 rounded-full", bill ? "bg-brand-solid" : "bg-success-solid")} />
                                    </div>
                                    {bill ? (
                                        <div>
                                            <p className="text-lg font-semibold text-brand-secondary tabular-nums">{formatRupees(bill.total)}</p>
                                            <p className="text-xs text-tertiary">
                                                {bill.status === "checked_out" ? "Awaiting payment" : plural(bill.item_count, "item")}
                                            </p>
                                        </div>
                                    ) : (
                                        <p className="text-sm text-tertiary">Free</p>
                                    )}
                                </Link>
                            </li>
                        );
                    })}
                </ul>
            )}
        </>
    );
};
