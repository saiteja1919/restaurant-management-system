import { useEffect, useState } from "react";
import { ArrowLeft, Edit01, Grid01, Trash01 } from "@untitledui/icons";
import { Link, useParams } from "react-router";
import { EmptyState } from "@/components/application/empty-state/empty-state";
import { Button } from "@/components/base/buttons/button";
import { ButtonUtility } from "@/components/base/buttons/button-utility";
import { Input } from "@/components/base/input/input";
import { ErrorBanner } from "@/components/feedback/error-banner";
import { FormModal } from "@/components/feedback/form-modal";
import { PageHeader } from "@/components/layout/page-header";
import { api } from "@/lib/api";
import { formatRupees, plural } from "@/lib/format";
import { tableLabel, tableNumbers } from "@/lib/tables";
import { useAsync } from "@/lib/use-async";
import { useAuth } from "@/providers/auth-provider";
import { cx } from "@/utils/cx";

const REFRESH_MS = 15_000;

type TableAction = { type: "rename" | "delete"; number: number; label: string; name?: string };

const TableActionModal = ({ restaurantId, action, onClose, onSaved }: {
    restaurantId: number;
    action: TableAction;
    onClose: () => void;
    onSaved: () => void;
}) => {
    const [name, setName] = useState(action.name ?? "");
    const [isSubmitting, setIsSubmitting] = useState(false);
    const [error, setError] = useState<string>();
    const isDeleting = action.type === "delete";

    const submit = async () => {
        if (isSubmitting) return;
        setIsSubmitting(true);
        setError(undefined);
        try {
            if (isDeleting) await api.deleteTable(restaurantId, action.number);
            else await api.renameTable(restaurantId, action.number, name.trim() || null);
            onSaved();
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
            onOpenChange={(open) => { if (!open && !isSubmitting) onClose(); }}
            icon={isDeleting ? Trash01 : Edit01}
            title={isDeleting ? `Delete ${action.label}?` : `Rename ${action.label}`}
            description={isDeleting ? "This table will be removed from the floor. Its past orders will stay in order history." : undefined}
            submitLabel={isDeleting ? "Delete table" : "Save name"}
            isSubmitting={isSubmitting}
            error={error}
            onSubmit={submit}
        >
            {!isDeleting && <Input autoFocus label="Table name" maxLength={80} value={name} onChange={setName} hint={`Leave blank to use Table ${action.number}.`} />}
        </FormModal>
    );
};

/** The restaurant's tables. Occupied ones show their running total. */
export const Tables = () => {
    const restaurantId = Number(useParams().restaurantId);
    return <TableGrid key={restaurantId} restaurantId={restaurantId} />;
};

const TableGrid = ({ restaurantId }: { restaurantId: number }) => {
    const isAdmin = useAuth().user?.role === "admin";
    const restaurant = useAsync(() => api.getRestaurant(restaurantId), [restaurantId]);
    const layout = useAsync(() => api.getTableLayout(restaurantId), [restaurantId]);
    const bills = useAsync(() => api.listCurrentTableOrders(restaurantId), [restaurantId]);
    const [action, setAction] = useState<TableAction>();

    // Other staff may be serving the same room.
    const { reload: reloadBills } = bills;
    const { reload: reloadLayout } = layout;
    useEffect(() => {
        const timer = setInterval(() => void Promise.all([reloadBills(), reloadLayout()]), REFRESH_MS);
        return () => clearInterval(timer);
    }, [reloadBills, reloadLayout]);

    const r = restaurant.data;
    const error = restaurant.error ?? layout.error ?? bills.error;
    const billByTable = new Map(bills.data?.map((b) => [b.table_number, b]));
    const configured = new Set(tableNumbers(layout.data));
    const tables = r && layout.data && bills.data ? Array.from(new Set([...configured, ...billByTable.keys()])) : [];
    const refresh = () => void Promise.all([restaurant.reload(), reloadLayout(), reloadBills()]);

    return (
        <>
            <Button href={isAdmin ? `/restaurants/${restaurantId}` : "/"} color="link-gray" size="sm" iconLeading={ArrowLeft} className="mb-6">
                {isAdmin ? "Restaurant details" : "My restaurants"}
            </Button>
            <PageHeader
                title={r?.name ?? (restaurant.error ? "Restaurant" : "Loading…")}
                description={r && (layout.data && bills.data ? `${r.location} · ${billByTable.size} of ${plural(tables.length, "table")} occupied` : r.location)}
                actions={<Button href={`/restaurants/${restaurantId}/takeaway`}>Takeaway order</Button>}
            />
            {error && (
                <div className="mb-6">
                    <ErrorBanner error={error} onRetry={refresh} />
                </div>
            )}
            {r && layout.data && bills.data && tables.length === 0 && (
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
                        const label = tableLabel(table, layout.data);
                        return (
                            <li key={table}>
                                <Link
                                    to={`/restaurants/${restaurantId}/tables/${table}`}
                                    className={cx(
                                        "flex min-h-28 flex-col justify-between gap-2 rounded-xl p-4 shadow-xs ring-1 outline-focus-ring transition duration-100 ease-linear focus-visible:outline-2",
                                        bill ? "bg-brand-primary ring-brand" : "bg-primary ring-secondary hover:ring-primary",
                                    )}
                                >
                                    <div className="flex items-center justify-between gap-2">
                                        <span className="min-w-0 text-md font-semibold break-words text-primary">{label}</span>
                                        <span aria-hidden="true" className={cx("size-2.5 shrink-0 rounded-full", bill ? "bg-brand-solid" : "bg-success-solid")} />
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
                                {isAdmin && configured.has(table) && (
                                    <div className="mt-1.5 flex justify-end gap-1">
                                        <ButtonUtility
                                            icon={Edit01}
                                            tooltip={`Rename ${label}`}
                                            onClick={() => setAction({ type: "rename", number: table, label, name: layout.data?.names[table] })}
                                        />
                                        <ButtonUtility
                                            icon={Trash01}
                                            tooltip={`Delete ${label}`}
                                            isDisabled={!!bill}
                                            onClick={() => setAction({ type: "delete", number: table, label })}
                                        />
                                    </div>
                                )}
                            </li>
                        );
                    })}
                </ul>
            )}
            {action && <TableActionModal restaurantId={restaurantId} action={action} onClose={() => setAction(undefined)} onSaved={refresh} />}
        </>
    );
};
