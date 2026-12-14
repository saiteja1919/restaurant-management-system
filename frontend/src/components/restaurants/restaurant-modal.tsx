import { useEffect, useState } from "react";
import { Building02, MarkerPin01 } from "@untitledui/icons";
import { Button } from "@/components/base/buttons/button";
import { Checkbox } from "@/components/base/checkbox/checkbox";
import { FormModal } from "@/components/feedback/form-modal";
import { Input } from "@/components/base/input/input";
import { InputNumber } from "@/components/base/input/input-number";
import { ApiError, type Restaurant, api } from "@/lib/api";
import { plural } from "@/lib/format";
import { tableNumbers, tableOptionLabel } from "@/lib/tables";
import { useAsync } from "@/lib/use-async";

interface RestaurantModalProps {
    isOpen: boolean;
    onOpenChange: (isOpen: boolean) => void;
    restaurant?: Restaurant;
    onSaved: (restaurant: Restaurant) => void;
}

export const RestaurantModal = ({ isOpen, onOpenChange, restaurant, onSaved }: RestaurantModalProps) => {
    const [name, setName] = useState("");
    const [location, setLocation] = useState("");
    const [tableCount, setTableCount] = useState<number>(10);
    const [chosen, setChosen] = useState<number[]>();
    const [isSubmitting, setIsSubmitting] = useState(false);
    const [error, setError] = useState<ApiError>();
    const restaurantId = restaurant?.id;
    const details = useAsync(async () => {
        if (!isOpen || restaurantId === undefined) return undefined;
        const [layout, bills] = await Promise.all([api.getTableLayout(restaurantId), api.listCurrentTableOrders(restaurantId)]);
        return { layout, occupied: new Set(bills.map((bill) => bill.table_number)) };
    }, [isOpen, restaurantId]);

    useEffect(() => {
        if (isOpen) {
            setName(restaurant?.name ?? "");
            setLocation(restaurant?.location ?? "");
            setTableCount(restaurant?.table_count ?? 10);
            setChosen(undefined);
            setError(undefined);
        }
    }, [isOpen, restaurant]);

    const configuredCount = details.data?.layout.ranges.reduce((count, [first, last]) => count + last - first + 1, 0);
    const reduction = (configuredCount ?? restaurant?.table_count ?? 0) - tableCount;
    const isReducing = reduction > 0;
    const tables = isReducing ? tableNumbers(details.data?.layout) : [];
    const free = tables.filter((table) => !details.data?.occupied.has(table));
    const removal = isReducing ? chosen?.filter((table) => free.includes(table)) ?? free.slice(-reduction) : [];
    const canSubmit = !!name.trim() && !!location.trim() && Number.isSafeInteger(tableCount) && tableCount >= 0 &&
        !(isReducing && (details.isLoading || details.error || !details.data || removal.length !== reduction));

    const submit = async () => {
        if (!canSubmit || isSubmitting) return;
        setIsSubmitting(true);
        setError(undefined);
        try {
            const input = { name, location, table_count: tableCount };
            onSaved(restaurant ? await api.updateRestaurant(restaurant.id, { ...input, remove_tables: removal }) : await api.createRestaurant(input));
            onOpenChange(false);
        } catch (err) {
            setError(err as ApiError);
            if (err instanceof ApiError && err.status === 409) void details.reload();
        } finally {
            setIsSubmitting(false);
        }
    };

    const fieldError = (field: string) => error?.fieldErrors?.[field];
    const hasFieldErrors = error && Object.keys(error.fieldErrors ?? {}).length > 0;

    return (
        <FormModal
            isOpen={isOpen}
            onOpenChange={onOpenChange}
            icon={Building02}
            title={restaurant ? `Edit ${restaurant.name}` : "Add a restaurant"}
            description={restaurant ? "Change its name, location or number of tables." : "Register a new location. You can assign menus to it afterwards."}
            submitLabel={restaurant ? "Save changes" : "Add restaurant"}
            isSubmitting={isSubmitting}
            isSubmitDisabled={!canSubmit}
            error={hasFieldErrors ? undefined : error?.message}
            onSubmit={submit}
        >
            <Input
                autoFocus
                isRequired
                label="Restaurant name"
                placeholder="e.g. Spice Route"
                value={name}
                onChange={setName}
                isInvalid={!!fieldError("name")}
                hint={fieldError("name")}
            />
            <Input
                isRequired
                label="Location"
                placeholder="e.g. Banjara Hills, Hyderabad"
                icon={MarkerPin01}
                value={location}
                onChange={setLocation}
                isInvalid={!!fieldError("location")}
                hint={fieldError("location")}
            />
            <InputNumber
                isRequired
                label="Number of tables"
                minValue={0}
                step={1}
                value={tableCount}
                onChange={(count) => {
                    setTableCount(count);
                    setChosen(undefined);
                }}
                isInvalid={!!fieldError("table_count")}
                hint={fieldError("table_count") ?? "Dine-in orders are taken against these tables."}
            />
            {isReducing && (
                details.isLoading ? <p role="status" className="text-sm text-tertiary">Loading tables…</p>
                : details.error ? (
                    <div className="flex flex-col items-start gap-2">
                        <p className="text-sm text-error-primary">{details.error.message}</p>
                        <Button color="secondary" size="sm" onClick={() => void details.reload()}>Reload tables</Button>
                    </div>
                ) : details.data && (
                    <fieldset className="flex flex-col gap-2">
                        <legend className="text-sm font-medium text-secondary">Choose {plural(reduction, "table")} to remove</legend>
                        {free.length < reduction ? (
                            <p className="text-sm text-tertiary">Only {plural(free.length, "table")} can be removed. Occupied tables must be closed first.</p>
                        ) : (
                            <p className="text-sm text-tertiary">{removal.length} of {reduction} selected</p>
                        )}
                        <div className="flex max-h-44 flex-col gap-2 overflow-y-auto rounded-lg border border-secondary p-3">
                            {tables.map((table) => (
                                <Checkbox
                                    key={table}
                                    label={tableOptionLabel(table, details.data?.layout)}
                                    hint={details.data?.occupied.has(table) ? "Occupied" : undefined}
                                    isDisabled={isSubmitting || details.data?.occupied.has(table)}
                                    isSelected={removal.includes(table)}
                                    onChange={(selected) => setChosen(selected ? [...removal, table] : removal.filter((number) => number !== table))}
                                />
                            ))}
                        </div>
                    </fieldset>
                )
            )}
        </FormModal>
    );
};
