import { Input } from "@/components/base/input/input";
import { InlineError } from "@/components/feedback/error-banner";
import { type RestaurantMenuItem, api } from "@/lib/api";
import { formatRupees } from "@/lib/format";
import { useAsync } from "@/lib/use-async";

interface Restaurant {
    id: number;
    name: string;
}

/** Each restaurant's version of one item, by restaurant id. Loads nothing without an item or when not `enabled`. */
export function useRestaurantVersions(restaurants: Restaurant[], itemId: number | undefined, enabled: boolean) {
    const ids = restaurants.map((r) => r.id).join(",");
    return useAsync(async () => {
        if (!enabled || itemId === undefined || !ids) return {};
        const lists = await Promise.all(restaurants.map((r) => api.listRestaurantMenuItems(r.id, true)));
        return Object.fromEntries(restaurants.map((r, i) => [r.id, lists[i].find((item) => item.id === itemId)])) as Record<
            number,
            RestaurantMenuItem | undefined
        >;
    }, [ids, itemId, enabled]);
}

const portionName = (label: string) => (label === "standard" || !label.trim() ? "Price" : label);
const statusNote = (version?: RestaurantMenuItem) =>
    version?.status === "discontinued" ? "Discontinued here" : version?.status === "out_of_stock" ? "Out of stock" : undefined;

interface PortionColumn {
    key: number;
    label: string;
    /** The default menu's price, as typed in the form. */
    amount: string;
}

interface RestaurantPriceGridProps {
    restaurants: Restaurant[];
    portions: PortionColumn[];
    /** Restaurant id → portion key → its own price; blank uses the default menu's price. */
    values: Record<number, Record<number, string>>;
    onChange: (restaurantId: number, portionKey: number, amount: string) => void;
    versions?: Record<number, RestaurantMenuItem | undefined>;
    isLoading?: boolean;
    error?: string;
    isDisabled?: boolean;
}

/** One row per restaurant with a price for each portion, under the default menu's prices. */
export const RestaurantPriceGrid = ({ restaurants, portions, values, onChange, versions, isLoading, error, isDisabled }: RestaurantPriceGridProps) => (
    <div className="flex flex-col gap-2">
        <p className="text-sm font-medium text-secondary">Prices at each restaurant</p>
        {error && <InlineError message={`Could not load the restaurants' prices: ${error}`} />}
        <div className="overflow-x-auto rounded-xl ring-1 ring-secondary">
            <table className="w-full text-left text-sm">
                <thead className="bg-secondary text-xs font-semibold text-quaternary">
                    <tr>
                        <th className="px-3 py-2">Restaurant</th>
                        {portions.map((p) => (
                            <th key={p.key} className="px-3 py-2 wrap-anywhere">
                                {portionName(p.label)}
                            </th>
                        ))}
                    </tr>
                </thead>
                <tbody className="divide-y divide-secondary">
                    <tr>
                        <td className="px-3 py-2 font-medium text-secondary">Default menu</td>
                        {portions.map((p) => (
                            <td key={p.key} className="px-3 py-2 text-tertiary tabular-nums">
                                {p.amount.trim() ? formatRupees(p.amount.trim()) : "—"}
                            </td>
                        ))}
                    </tr>
                    {restaurants.map((r) => (
                        <tr key={r.id}>
                            <td className="px-3 py-2">
                                <p className="font-medium text-primary">{r.name}</p>
                                {statusNote(versions?.[r.id]) && <p className="text-xs text-tertiary">{statusNote(versions?.[r.id])}</p>}
                            </td>
                            {portions.map((p) => (
                                <td key={p.key} className="min-w-28 px-3 py-1.5">
                                    <Input
                                        size="sm"
                                        aria-label={`${portionName(p.label)} price at ${r.name} in rupees`}
                                        placeholder={isLoading ? "…" : p.amount.trim() ? formatRupees(p.amount.trim()) : "₹ 0.00"}
                                        inputMode="decimal"
                                        value={values[r.id]?.[p.key] ?? ""}
                                        onChange={(amount) => onChange(r.id, p.key, amount)}
                                        isDisabled={isDisabled || isLoading || !!error}
                                    />
                                </td>
                            ))}
                        </tr>
                    ))}
                </tbody>
            </table>
        </div>
        <p className="text-sm text-tertiary">
            Leave a price blank to sell at the default menu's price. Changing a default price above resets that price at every restaurant.
        </p>
    </div>
);

interface RestaurantPriceListProps {
    restaurants: Restaurant[];
    versions?: Record<number, RestaurantMenuItem | undefined>;
    isLoading?: boolean;
    error?: string;
}

/** Read-only: what each restaurant charges for the item now. */
export const RestaurantPriceList = ({ restaurants, versions, isLoading, error }: RestaurantPriceListProps) => (
    <div className="flex flex-col gap-2">
        <p className="text-sm font-medium text-secondary">Prices at each restaurant</p>
        {error ? (
            <InlineError message={`Could not load the restaurants' prices: ${error}`} />
        ) : (
            <ul className="divide-y divide-secondary rounded-xl text-sm ring-1 ring-secondary">
                {restaurants.map((r) => {
                    const version = versions?.[r.id];
                    return (
                        <li key={r.id} className="flex flex-wrap items-center justify-between gap-2 px-3 py-2">
                            <span className="font-medium text-primary">{r.name}</span>
                            <span className="text-tertiary tabular-nums">
                                {isLoading
                                    ? "Loading…"
                                    : version
                                      ? [
                                            Object.entries(version.prices)
                                                .map(([label, amount]) => `${label === "standard" ? "" : `${label} `}${formatRupees(amount)}`)
                                                .join(" · "),
                                            statusNote(version),
                                        ]
                                            .filter(Boolean)
                                            .join(" — ")
                                      : "—"}
                            </span>
                        </li>
                    );
                })}
            </ul>
        )}
    </div>
);
