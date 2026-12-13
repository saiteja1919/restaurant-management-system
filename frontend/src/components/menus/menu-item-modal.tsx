import { useEffect, useState } from "react";
import { Plus, Receipt, Trash01 } from "@untitledui/icons";
import { Button } from "@/components/base/buttons/button";
import { ButtonUtility } from "@/components/base/buttons/button-utility";
import { Input } from "@/components/base/input/input";
import { Label } from "@/components/base/input/label";
import { TextArea } from "@/components/base/textarea/textarea";
import { FormModal } from "@/components/feedback/form-modal";
import { RestaurantPriceGrid, useRestaurantVersions } from "@/components/menus/restaurant-prices";
import { MenuImageUpload } from "@/components/menus/image-upload";
import { RestaurantScope, type Scope, initialScope, isScopeEmpty } from "@/components/menus/restaurant-scope";
import { ApiError, type MenuItem, type RestaurantMenuItem, type RestaurantPrices, api } from "@/lib/api";
import { formatRupees } from "@/lib/format";
import { validatePrices } from "@/lib/menu-items-csv";
import { cx } from "@/utils/cx";

interface PortionRow {
    key: number;
    label: string;
    amount: string;
    /** On the default menu: at a restaurant its label is fixed and it cannot be removed. */
    fromMenu?: boolean;
}

type ItemValues = Pick<MenuItem, "name" | "category" | "description" | "image_url" | "prices">;

interface MenuItemModalProps {
    isOpen: boolean;
    onOpenChange: (isOpen: boolean) => void;
    menuId: number;
    /** When set, the modal edits this item (as the default menu has it) instead of adding a new one. */
    item?: MenuItem;
    /** Categories already used on this menu, offered as quick picks. */
    categories: string[];
    onSaved: () => void;
    /** Restaurants serving the menu. With any, the admin chooses where the add or edit applies. */
    restaurants?: { id: number; name: string }[];
    /** The restaurant being viewed, chosen by default; undefined for the default menu. */
    viewRestaurantId?: number;
    /** The item as the viewed restaurant sells it, used to fill the form for a per-restaurant edit. */
    restaurantItem?: RestaurantMenuItem;
}

let nextKey = 1;
const row = (label = "", amount = "", fromMenu = false): PortionRow => ({ key: nextKey++, label, amount, fromMenu });
const priceList = (prices: MenuItem["prices"]) =>
    Object.entries(prices)
        .map(([label, amount]) => `${label === "standard" ? "" : `${label} `}${formatRupees(amount)}`)
        .join(", ");

export const MenuItemModal = ({
    isOpen,
    onOpenChange,
    menuId,
    item,
    categories,
    onSaved,
    restaurants = [],
    viewRestaurantId,
    restaurantItem,
}: MenuItemModalProps) => {
    const [scope, setScope] = useState<Scope>(initialScope(viewRestaurantId));
    const [name, setName] = useState("");
    const [category, setCategory] = useState("");
    const [description, setDescription] = useState("");
    const [imageUrl, setImageUrl] = useState("");
    const [imageBusy, setImageBusy] = useState(false);
    const [portions, setPortions] = useState<PortionRow[]>([row("standard")]);
    const [isSubmitting, setIsSubmitting] = useState(false);
    const [error, setError] = useState<string>();
    const [fieldErrors, setFieldErrors] = useState<Record<string, string>>({});

    const [cells, setCells] = useState<Record<number, Record<number, string>>>({});

    const perRestaurant = restaurants.length > 0 && !scope.all;
    // Editing for chosen restaurants keeps the menu's portions; only their prices change. With the default menu chosen too, the menu changes.
    const isHere = !!item && perRestaurant && !scope.includeDefault;
    // For all restaurants, each restaurant's prices are shown and can be set in the same save.
    const showGrid = restaurants.length > 0 && scope.all;
    const versions = useRestaurantVersions(restaurants, item?.id, isOpen && showGrid && !!item);
    const ownVersion = item && restaurantItem?.id === item.id ? restaurantItem : undefined;
    const chosenNames = restaurants
        .filter((r) => scope.ids.includes(r.id))
        .map((r) => r.name)
        .join(", ");

    const fill = (source?: ItemValues) => {
        setName(source?.name ?? "");
        setCategory(source?.category ?? "");
        setDescription(source?.description ?? "");
        setImageUrl(source?.image_url ?? "");
        setPortions(source ? Object.entries(source.prices).map(([label, amount]) => row(label, amount, !!item && label in item.prices)) : [row("standard")]);
        setError(undefined);
        setFieldErrors({});
    };

    useEffect(() => {
        // A new item always goes on the default menu.
        if (isOpen) setScope(restaurants.length ? { ...initialScope(viewRestaurantId), includeDefault: !item } : { all: true, ids: [] });
        // Only when the modal opens: later changes are the admin's choice.
        // eslint-disable-next-line react-hooks/exhaustive-deps
    }, [isOpen]);

    useEffect(() => {
        // Each choice starts from its own values: the viewed restaurant's version or the default menu.
        if (isOpen && item) fill(isHere ? (ownVersion ?? item) : item);
        // eslint-disable-next-line react-hooks/exhaustive-deps
    }, [isOpen, item, ownVersion, isHere]);

    useEffect(() => {
        if (isOpen && !item) fill(undefined);
        // eslint-disable-next-line react-hooks/exhaustive-deps
    }, [isOpen, item]);

    // Each restaurant's own prices as it has them now, by portion row.
    useEffect(() => {
        if (!isOpen) return;
        const own = versions.data ?? {};
        setCells(
            Object.fromEntries(
                restaurants.map((r) => [
                    r.id,
                    Object.fromEntries(
                        portions.flatMap((p) => (p.label in (own[r.id]?.price_overrides ?? {}) ? [[p.key, own[r.id]!.price_overrides[p.label]]] : [])),
                    ),
                ]),
            ),
        );
        // Only when the prices arrive or the modal opens: the portion rows are read as they are then.
        // eslint-disable-next-line react-hooks/exhaustive-deps
    }, [isOpen, versions.data]);

    const updatePortion = (key: number, patch: Partial<PortionRow>) => {
        setPortions((rows) => rows.map((r) => (r.key === key ? { ...r, ...patch } : r)));
        // A new default price reaches every restaurant, as the description says.
        if (patch.amount !== undefined) setCells((all) => Object.fromEntries(Object.entries(all).map(([id, row]) => [id, { ...row, [key]: "" }])));
    };
    const usePreset = (labels: string[]) => setPortions(labels.map((label) => row(label)));

    const submit = async () => {
        if (imageBusy || isSubmitting) return;
        const { prices, errors } = validatePrices(portions.map((p) => [p.label, p.amount]));
        if (errors.length) {
            setFieldErrors({ prices: errors[0] });
            return;
        }

        const payload = {
            name,
            category,
            description: description.trim() || null,
            image_url: imageUrl.trim() || null,
            prices,
        };

        // Blank cells follow the default menu. Sent for every restaurant when editing, so cleared cells drop old prices.
        let restaurantPrices: RestaurantPrices | undefined;
        if (showGrid && !(item && !versions.data)) {
            restaurantPrices = {};
            for (const r of restaurants) {
                const entries = portions.filter((p) => (cells[r.id]?.[p.key] ?? "").trim()).map((p): [string, string] => [p.label, cells[r.id][p.key]]);
                if (entries.length === 0) {
                    if (item) restaurantPrices[r.id] = {};
                    continue;
                }
                const own = validatePrices(entries);
                if (own.errors.length) {
                    setFieldErrors({ restaurantPrices: `${r.name}: ${own.errors[0]}` });
                    return;
                }
                restaurantPrices[r.id] = own.prices;
            }
        }

        setIsSubmitting(true);
        setError(undefined);
        setFieldErrors({});
        try {
            if (isHere) await api.setItemAtRestaurants(item.id, scope.ids, payload);
            else if (item && perRestaurant) await api.saveMenuItems(menuId, [{ id: item.id, ...payload }], { restaurant_ids: scope.ids, update_default: true });
            else if (item) await api.updateMenuItem(item.id, { ...payload, ...(restaurantPrices && { restaurant_prices: restaurantPrices }) });
            else await api.addMenuItem(menuId, payload, perRestaurant ? scope.ids : undefined, restaurantPrices);
            onSaved();
            onOpenChange(false);
        } catch (err) {
            const apiError = err as ApiError;
            const shown = ["name", "category", "prices"].filter((field) => apiError.fieldErrors?.[field]);
            if (shown.length) setFieldErrors(apiError.fieldErrors);
            else setError(apiError.issues?.length ? apiError.issues.map((issue) => issue.msg.replace(/^Value error, /, "")).join(" ") : apiError.message);
        } finally {
            setIsSubmitting(false);
        }
    };

    const quickCategories = categories.filter((c) => c.toLowerCase() !== category.trim().toLowerCase()).slice(0, 6);

    const description_ = !item
        ? perRestaurant
            ? chosenNames
                ? `The item is added to the default menu and sold only at ${chosenNames}. The others get it as discontinued.`
                : "The item is added to the default menu only. Every restaurant gets it as discontinued until you make it available there."
            : "Give the item a category and a price for each portion size. Every restaurant on this menu sells it."
        : isHere
          ? scope.ids.length === 1
              ? `Changes apply only at ${chosenNames}. Other restaurants and the default menu stay as they are.`
              : `Changes apply only at ${chosenNames || "the restaurants you choose"}. Each gets these values, replacing its own earlier changes.`
          : perRestaurant
            ? chosenNames
                ? `Changes the default menu and ${chosenNames}. The other restaurants keep selling the item as they do now.`
                : "Changes only the default menu. Every restaurant keeps selling the item as it does now."
            : restaurants.length
              ? "Changes apply at every restaurant on this menu. Details you edit replace what any restaurant changed for itself; set each restaurant's prices below."
              : "Changes apply everywhere this menu is served.";

    return (
        <FormModal
            isOpen={isOpen}
            onOpenChange={(open) => { if (!imageBusy) onOpenChange(open); }}
            icon={Receipt}
            title={item ? `Edit ${isHere ? (ownVersion ?? item).name : item.name}` : "Add a menu item"}
            description={description_}
            submitLabel={item ? "Save changes" : "Add item"}
            isSubmitting={isSubmitting || imageBusy}
            isSubmitDisabled={!name.trim() || !category.trim() || (!!item && isScopeEmpty(scope)) || (showGrid && !!item && versions.isLoading)}
            error={error}
            onSubmit={submit}
            width="lg"
        >
            {/* At a restaurant, Edit changes only that restaurant, so there is nothing to choose. */}
            {restaurants.length > 0 && !(item && viewRestaurantId !== undefined) && (
                <RestaurantScope
                    label={item ? "Apply changes to" : "Sell this item at"}
                    allLabel={item ? "All restaurants (default menu)" : "All restaurants on this menu"}
                    restaurants={restaurants}
                    value={scope}
                    onChange={setScope}
                    isDisabled={isSubmitting}
                    withDefault
                    isDefaultLocked={!item}
                    defaultHint={
                        item
                            ? "Changes the menu itself. Restaurants you don't choose keep selling the item as they do now."
                            : "New items always go on the default menu. With no restaurant chosen, every restaurant gets it as discontinued."
                    }
                />
            )}
            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
                <Input
                    autoFocus
                    isRequired
                    label="Item name"
                    placeholder="e.g. Paneer Tikka"
                    value={name}
                    onChange={setName}
                    isInvalid={!!fieldErrors.name}
                    hint={fieldErrors.name && "Enter an item name"}
                />
                <div className="flex flex-col gap-1.5">
                    <Input
                        isRequired
                        label="Category"
                        placeholder="e.g. Starters"
                        value={category}
                        onChange={setCategory}
                        isInvalid={!!fieldErrors.category}
                        hint={fieldErrors.category && "Enter a category"}
                    />
                    {quickCategories.length > 0 && (
                        <div className="flex flex-wrap gap-1.5">
                            {quickCategories.map((c) => (
                                <button
                                    key={c}
                                    type="button"
                                    onClick={() => setCategory(c)}
                                    className="rounded-md bg-primary px-2 py-0.5 text-xs font-medium text-secondary ring-1 ring-primary transition duration-100 ease-linear ring-inset hover:bg-primary_hover"
                                >
                                    {c}
                                </button>
                            ))}
                        </div>
                    )}
                </div>
            </div>

            {/* Portion prices */}
            <div className="flex flex-col gap-2">
                <div className="flex flex-wrap items-center justify-between gap-2">
                    <Label isRequired>Portion prices</Label>
                    {isHere && (ownVersion?.customized.length ?? 0) > 0 && (
                        <Button type="button" size="xs" color="link-color" onClick={() => fill(item)}>
                            Use the default menu's values
                        </Button>
                    )}
                    {!isHere && (
                        <div className="flex gap-1.5">
                            <Button type="button" size="xs" color="tertiary" onClick={() => usePreset(["standard"])}>
                                Single price
                            </Button>
                            <Button type="button" size="xs" color="tertiary" onClick={() => usePreset(["Half", "Full"])}>
                                Half / Full
                            </Button>
                            <Button type="button" size="xs" color="tertiary" onClick={() => usePreset(["30 ml", "60 ml", "90 ml"])}>
                                30 / 60 / 90 ml
                            </Button>
                        </div>
                    )}
                </div>

                <div className={cx("flex flex-col gap-2 rounded-xl bg-secondary p-3", fieldErrors.prices && "ring-1 ring-error_subtle")}>
                    {portions.map((p, index) => (
                        <div key={p.key} className="flex items-start gap-2">
                            <Input
                                size="sm"
                                aria-label={`Portion ${index + 1} label`}
                                placeholder={isHere ? "e.g. Quarter" : "e.g. Half, 330 ml"}
                                value={p.label}
                                onChange={(label) => updatePortion(p.key, { label })}
                                isDisabled={isHere && p.fromMenu}
                                className="flex-1"
                            />
                            <Input
                                size="sm"
                                aria-label={`Portion ${index + 1} price in rupees`}
                                placeholder={isHere && p.fromMenu ? formatRupees(item.prices[p.label] ?? "0") : "₹ 0.00"}
                                inputMode="decimal"
                                value={p.amount}
                                onChange={(amount) => updatePortion(p.key, { amount })}
                                className="w-32 shrink-0"
                            />
                            {isHere && p.fromMenu ? (
                                // Keeps the row the same width as rows with a remove button.
                                <span className="size-9 shrink-0" aria-hidden="true" />
                            ) : (
                                <ButtonUtility
                                    size="sm"
                                    color="tertiary"
                                    icon={Trash01}
                                    tooltip={isHere ? "Stop selling this portion here" : "Remove portion"}
                                    isDisabled={portions.length === 1}
                                    onClick={() => setPortions((rows) => rows.filter((r) => r.key !== p.key))}
                                />
                            )}
                        </div>
                    ))}
                    <Button
                        type="button"
                        size="sm"
                        color="link-color"
                        iconLeading={Plus}
                        className="self-start"
                        onClick={() => setPortions((r) => [...r, row()])}
                    >
                        {isHere ? `Add a portion only for ${chosenNames || "these restaurants"}` : "Add portion"}
                    </Button>
                </div>
                <p className={cx("text-sm", fieldErrors.prices ? "text-error-primary" : "text-tertiary")}>
                    {fieldErrors.prices ??
                        (isHere
                            ? `Rupees with up to 2 decimals. The default menu's portions stay; leave a price blank to use its price (${priceList(item.prices)}). Added portions are sold only here.`
                            : "Rupees with up to 2 decimals. Leave the label blank for a single “standard” price.")}
                </p>
            </div>

            {showGrid && (
                <div className="flex flex-col gap-1.5">
                    <RestaurantPriceGrid
                        restaurants={restaurants}
                        portions={portions}
                        values={cells}
                        onChange={(restaurantId, portionKey, amount) =>
                            setCells((all) => ({ ...all, [restaurantId]: { ...all[restaurantId], [portionKey]: amount } }))
                        }
                        versions={versions.data}
                        isLoading={!!item && versions.isLoading}
                        error={item ? versions.error?.message : undefined}
                        isDisabled={isSubmitting}
                    />
                    {fieldErrors.restaurantPrices && <p className="text-sm text-error-primary">{fieldErrors.restaurantPrices}</p>}
                </div>
            )}

            <TextArea
                label="Description"
                placeholder="Optional — what's in it, spice level, allergens…"
                rows={3}
                value={description}
                onChange={setDescription}
            />
            <MenuImageUpload disabled={isSubmitting} onBusyChange={setImageBusy} onUploaded={(_, url) => setImageUrl(url)} />
            {imageUrl && <img src={imageUrl} alt="Menu item preview" className="size-32 rounded-lg object-cover" />}
            {imageUrl && <Button type="button" color="secondary" isDisabled={isSubmitting || imageBusy} onClick={() => setImageUrl("")}>Remove image</Button>}
            <Input label="Image URL" placeholder="Optional, https://…" value={imageUrl} onChange={setImageUrl} isDisabled={isSubmitting || imageBusy} />
        </FormModal>
    );
};
