import { useMemo, useState } from "react";
import {
    ArrowLeft,
    BookOpen01,
    ChevronDown,
    Download01,
    Edit01,
    FileDownload02,
    Image01,
    Plus,
    RefreshCw01,
    SearchLg,
    Trash01,
    Upload01,
} from "@untitledui/icons";
import { useNavigate, useParams, useSearchParams } from "react-router";
import { EmptyState } from "@/components/application/empty-state/empty-state";
import { Badge } from "@/components/base/badges/badges";
import { Button } from "@/components/base/buttons/button";
import { ButtonUtility } from "@/components/base/buttons/button-utility";
import { Dropdown } from "@/components/base/dropdown/dropdown";
import { Input } from "@/components/base/input/input";
import { Select } from "@/components/base/select/select";
import { ErrorBanner, InlineError } from "@/components/feedback/error-banner";
import { FormModal } from "@/components/feedback/form-modal";
import { FeaturedIcon } from "@/components/foundations/featured-icon/featured-icon";
import { ImportItemsModal, exportFileName } from "@/components/menus/import-items-modal";
import { MenuItemModal } from "@/components/menus/menu-item-modal";
import { RestaurantPriceList, useRestaurantVersions } from "@/components/menus/restaurant-prices";
import { RestaurantScope, type Scope, initialScope, isScopeEmpty } from "@/components/menus/restaurant-scope";
import { TemplateModal } from "@/components/menus/template-builder";
import { ApiError, type MenuItem, type RestaurantItemStatus, type RestaurantMenuItem, api } from "@/lib/api";
import { formatRupees, plural } from "@/lib/format";
import { downloadCsv, itemsToCsv } from "@/lib/menu-items-csv";
import { useAsync } from "@/lib/use-async";
import { cx } from "@/utils/cx";

const ALL = "__all__";
/** The dropdown entry for the menu itself, as uploaded, shared by every restaurant. */
const DEFAULT_MENU = 0;

const STATUSES: { id: RestaurantItemStatus; label: string }[] = [
    { id: "available", label: "Available" },
    { id: "out_of_stock", label: "Out of stock" },
    { id: "discontinued", label: "Discontinued" },
];
const FIELD_NAMES = { name: "name", category: "category", description: "description", image_url: "image", prices: "prices" };

/** Restaurants that serve the menu. Admins only. */
async function loadRestaurantsServing(menuId: number) {
    const restaurants = await api.listRestaurants();
    const assigned = await Promise.all(restaurants.map((r) => api.listRestaurantMenus(r.id)));
    return restaurants.filter((_, i) => assigned[i].some((m) => m.id === menuId));
}

const ItemPrices = ({ prices, own, className }: { prices: MenuItem["prices"]; own?: RestaurantMenuItem; className?: string }) => (
    <div className={cx("flex flex-wrap gap-1.5", className)}>
        {Object.entries(own?.prices ?? prices).map(([label, amount]) => {
            const isOwn = own && label in own.price_overrides;
            const previousPrice = own?.menu_values.prices[label];
            return (
                <span
                    key={label}
                    title={
                        isOwn
                            ? previousPrice !== undefined
                                ? `Menu price ${formatRupees(previousPrice)}`
                                : "Sold only at this restaurant"
                            : undefined
                    }
                    className={cx(
                        "inline-flex items-center gap-1 rounded-md px-2 py-0.5 text-xs ring-1 ring-inset",
                        isOwn ? "bg-primary ring-brand" : "bg-secondary ring-secondary",
                    )}
                >
                    {label !== "standard" && <span className={isOwn ? "text-primary" : "text-tertiary"}>{label}</span>}
                    <span className="font-semibold text-primary tabular-nums">{formatRupees(amount)}</span>
                    {isOwn && previousPrice !== undefined && (
                        <span className="text-tertiary tabular-nums line-through">{formatRupees(previousPrice)}</span>
                    )}
                </span>
            );
        })}
    </div>
);

const DiscontinuedItemDetails = ({ item }: { item: MenuItem }) => (
    <>
        {item.description && <p className="text-sm wrap-break-word whitespace-pre-wrap text-tertiary">{item.description}</p>}
        <ItemPrices prices={item.prices} />
    </>
);

/** Available / Out of stock / Discontinued for one item at one restaurant. */
const StatusPicker = ({ item, isDisabled, onChange }: { item: RestaurantMenuItem; isDisabled?: boolean; onChange: (status: RestaurantItemStatus) => void }) => (
    <div
        role="group"
        aria-label={`${item.name} status`}
        className="flex w-max flex-wrap gap-0.5 rounded-lg bg-secondary p-0.5 ring-1 ring-secondary ring-inset"
    >
        {STATUSES.map((s) => {
            const isActive = item.status === s.id;
            return (
                <button
                    key={s.id}
                    type="button"
                    aria-pressed={isActive}
                    disabled={isDisabled}
                    onClick={() => !isActive && onChange(s.id)}
                    className={cx(
                        "rounded-md px-2 py-1 text-xs font-semibold transition duration-100 ease-linear disabled:cursor-not-allowed disabled:opacity-50",
                        isActive
                            ? cx(
                                  "bg-primary shadow-xs ring-1 ring-primary",
                                  s.id === "available" && "text-success-primary",
                                  s.id === "out_of_stock" && "text-warning-primary",
                                  s.id === "discontinued" && "text-error-primary",
                              )
                            : "text-quaternary hover:text-secondary",
                    )}
                >
                    {s.label}
                </button>
            );
        })}
    </div>
);

interface ItemCardProps {
    item: MenuItem;
    onEdit: () => void;
    onRemove: () => void;
    /** The item as the chosen restaurant sells it. */
    own?: RestaurantMenuItem;
    restaurantName?: string;
    onStatusChange?: (status: RestaurantItemStatus) => void;
    isChangingStatus?: boolean;
}

const ItemCard = ({ item, onEdit, onRemove, own, restaurantName, onStatusChange, isChangingStatus }: ItemCardProps) => {
    const shown = own ?? item;
    const [imageFailed, setImageFailed] = useState(false);
    const showImage = shown.image_url && !imageFailed;
    const isUnavailable = own && own.status !== "available";

    return (
        <li className="group flex gap-4 rounded-xl bg-primary p-4 shadow-xs ring-1 ring-secondary transition duration-100 ease-linear hover:ring-primary">
            <div
                className={cx(
                    "flex size-20 shrink-0 items-center justify-center overflow-hidden rounded-lg bg-secondary ring-1 ring-secondary",
                    isUnavailable && "opacity-50",
                )}
            >
                {showImage ? (
                    <img src={shown.image_url!} alt="" className="size-full object-cover" onError={() => setImageFailed(true)} />
                ) : (
                    <Image01 className="size-6 text-fg-quaternary" aria-hidden="true" />
                )}
            </div>
            <div className="flex min-w-0 flex-1 flex-col gap-2">
                <div className="flex items-start justify-between gap-2">
                    <div className={cx("min-w-0", isUnavailable && "opacity-50")}>
                        <p className="truncate text-md font-semibold text-primary">{shown.name}</p>
                        {shown.description && <p className="line-clamp-2 text-sm text-tertiary">{shown.description}</p>}
                    </div>
                    <div className="flex shrink-0 gap-1">
                        <ButtonUtility size="xs" color="tertiary" icon={Edit01} tooltip={`Edit ${shown.name}`} onClick={onEdit} />
                        {own?.status !== "discontinued" && (
                            <ButtonUtility size="xs" color="tertiary" icon={Trash01} tooltip={`Remove ${shown.name}`} onClick={onRemove} />
                        )}
                    </div>
                </div>
                <ItemPrices prices={item.prices} own={own} className={cx("mt-auto", isUnavailable && "opacity-50")} />
                {own && own.customized.length > 0 && (
                    <p className="text-xs text-tertiary">
                        Changed for {restaurantName}: {own.customized.map((field) => FIELD_NAMES[field]).join(", ")}
                    </p>
                )}
                {own && onStatusChange && <StatusPicker item={own} isDisabled={isChangingStatus} onChange={onStatusChange} />}
            </div>
        </li>
    );
};

export const MenuDetail = () => {
    const menuId = Number(useParams().menuId);
    const navigate = useNavigate();
    const menu = useAsync(() => api.getMenu(menuId, true), [menuId]);
    const [menuAction, setMenuAction] = useState<"rename" | "delete">();
    const [menuName, setMenuName] = useState("");
    const [isSavingMenu, setIsSavingMenu] = useState(false);
    const [menuActionError, setMenuActionError] = useState<string>();
    const openMenuAction = (action: "rename" | "delete") => {
        setMenuName(menu.data?.name ?? "");
        setMenuActionError(undefined);
        setMenuAction(action);
    };
    const submitMenuAction = async () => {
        setIsSavingMenu(true);
        setMenuActionError(undefined);
        try {
            if (menuAction === "delete") {
                await api.deleteMenu(menuId);
                void navigate("/menus", { replace: true });
            } else {
                await api.renameMenu(menuId, menuName.trim());
                await menu.reload();
            }
            setMenuAction(undefined);
        } catch (error) {
            setMenuActionError((error as Error).message);
        } finally {
            setIsSavingMenu(false);
        }
    };
    const [searchParams, setSearchParams] = useSearchParams();
    const serving = useAsync(() => loadRestaurantsServing(menuId), [menuId]);
    // The restaurant being managed, from the link; none means the default menu.
    const here = serving.data?.find((r) => r.id === Number(searchParams.get("restaurant")));
    const servingRestaurants = serving.data ?? [];
    const restaurantItems = useAsync(async () => (here ? api.listRestaurantMenuItems(here.id, true) : undefined), [here?.id]);
    const ownItems = useMemo(() => new Map(restaurantItems.data?.filter((i) => i.menu_id === menuId).map((i) => [i.id, i])), [restaurantItems.data, menuId]);
    const showRestaurant = (restaurantId: number) =>
        setSearchParams(
            (params) => {
                if (restaurantId === DEFAULT_MENU) params.delete("restaurant");
                else params.set("restaurant", String(restaurantId));
                return params;
            },
            { replace: true },
        );
    const [changingStatus, setChangingStatus] = useState<number>();
    const [hereError, setHereError] = useState<string>();
    const changeStatusHere = async (itemId: number, status: RestaurantItemStatus) => {
        if (!here || changingStatus !== undefined) return;
        setChangingStatus(itemId);
        setHereError(undefined);
        try {
            await api.setRestaurantItemStatus(here.id, itemId, status);
            await restaurantItems.reload();
        } catch (error) {
            setHereError((error as Error).message);
        } finally {
            setChangingStatus(undefined);
        }
    };
    const [exportError, setExportError] = useState<string>();
    /** Download the default menu, or one restaurant's version of it with the items it sells. */
    const exportCsv = async (restaurantId: number) => {
        const m = menu.data;
        if (!m) return;
        setExportError(undefined);
        if (restaurantId === DEFAULT_MENU) {
            downloadCsv(exportFileName(m.name), itemsToCsv(m.items.filter((item) => !item.is_discontinued && item.in_default)));
            return;
        }
        const restaurant = servingRestaurants.find((r) => r.id === restaurantId);
        try {
            const sold = (await api.listRestaurantMenuItems(restaurantId)).filter((item) => item.menu_id === m.id);
            if (sold.length === 0) setExportError(`${restaurant?.name} sells no items from this menu.`);
            else downloadCsv(exportFileName(m.name, restaurant?.name), itemsToCsv(sold));
        } catch (error) {
            setExportError(`Could not export ${restaurant?.name}'s items: ${(error as Error).message}`);
        }
    };
    const reloadAll = () => void Promise.all([menu.reload(), restaurantItems.reload()]);

    const [query, setQuery] = useState("");
    const [category, setCategory] = useState(ALL);
    const [editing, setEditing] = useState<MenuItem | undefined>();
    const [statusItem, setStatusItem] = useState<MenuItem>();
    const [isChangingStatus, setIsChangingStatus] = useState(false);
    const [statusError, setStatusError] = useState<string>();
    const [removeScope, setRemoveScope] = useState<Scope>(initialScope());
    const [isItemModalOpen, setIsItemModalOpen] = useState(false);
    const [isImportOpen, setIsImportOpen] = useState(false);
    const [isTemplateOpen, setIsTemplateOpen] = useState(false);

    const menuItems = useMemo(() => menu.data?.items.filter((item) => !item.is_discontinued) ?? [], [menu.data]);
    const discontinuedItems = menu.data?.items.filter((item) => item.is_discontinued) ?? [];
    // At a restaurant, its discontinued items move to the list at the end.
    const isDiscontinuedHere = (item: MenuItem) => !!here && ownItems.get(item.id)?.status === "discontinued";
    // The default menu leaves out items taken off it; restaurants that had them may still sell them.
    const items = useMemo(() => menuItems.filter((item) => (here ? !isDiscontinuedHere(item) : item.in_default)), [menuItems, here, ownItems]);
    const discontinuedHere = here ? menuItems.filter(isDiscontinuedHere) : [];
    const offDefault = here ? [] : menuItems.filter((item) => !item.in_default);
    const [puttingBack, setPuttingBack] = useState<number>();
    const putBackOnDefault = async (item: MenuItem) => {
        setPuttingBack(item.id);
        setHereError(undefined);
        try {
            await api.updateMenuItem(item.id, { in_default: true });
            await menu.reload();
        } catch (error) {
            setHereError((error as Error).message);
        } finally {
            setPuttingBack(undefined);
        }
    };
    // What the page shows for each item: the managed restaurant's version when there is one.
    const shown = (item: MenuItem) => (here && ownItems.get(item.id)) || item;
    const categories = useMemo(() => {
        const seen = new Map<string, string>();
        for (const item of items) {
            const c = ((here && ownItems.get(item.id)) || item).category;
            if (!seen.has(c.toLowerCase())) seen.set(c.toLowerCase(), c);
        }
        return [...seen.values()];
    }, [items, here, ownItems]);
    const menuCategories = useMemo(() => [...new Map(menuItems.map((i) => [i.category.toLowerCase(), i.category])).values()], [menuItems]);
    const shownCategory = categories.some((c) => c.toLowerCase() === category.toLowerCase()) ? category : ALL;

    const grouped = useMemo(() => {
        const q = query.trim().toLowerCase();
        const view = (item: MenuItem) => (here && ownItems.get(item.id)) || item;
        const visible = items.filter((item) => {
            const i = view(item);
            return (
                (shownCategory === ALL || i.category.toLowerCase() === shownCategory.toLowerCase()) &&
                (!q || i.name.toLowerCase().includes(q) || (i.description ?? "").toLowerCase().includes(q))
            );
        });
        return categories
            .map((c) => ({ category: c, items: visible.filter((i) => view(i).category.toLowerCase() === c.toLowerCase()) }))
            .filter((g) => g.items.length);
    }, [items, categories, shownCategory, query, here, ownItems]);

    const openAdd = () => {
        setEditing(undefined);
        setIsItemModalOpen(true);
    };
    const openEdit = (item: MenuItem) => {
        setEditing(item);
        setIsItemModalOpen(true);
    };
    const openStatusChange = (item: MenuItem) => {
        setStatusError(undefined);
        setRemoveScope(servingRestaurants.length ? initialScope(here?.id) : initialScope());
        setStatusItem(item);
    };
    const statusOwn = statusItem && here ? ownItems.get(statusItem.id) : undefined;
    // Removing from chosen restaurants discontinues it there; removing from all takes it off the default menu.
    const removesHere = !!statusItem && !statusItem.is_discontinued && servingRestaurants.length > 0 && !removeScope.all;
    // Removing for all restaurants shows what each charges now.
    const removeVersions = useRestaurantVersions(servingRestaurants, statusItem?.id, !!statusItem && !statusItem.is_discontinued && removeScope.all);
    const removesFromDefault = removesHere && !!removeScope.includeDefault;
    const removeNames = servingRestaurants
        .filter((r) => removeScope.ids.includes(r.id))
        .map((r) => r.name)
        .join(", ");
    const changeItemStatus = async () => {
        if (!statusItem || isChangingStatus) return;
        const discontinue = !statusItem.is_discontinued;
        setIsChangingStatus(true);
        setStatusError(undefined);
        try {
            if (removesHere) await api.setItemStatusAtRestaurants(statusItem.id, removeScope.ids, "discontinued", removesFromDefault ? false : undefined);
            else await api.updateMenuItem(statusItem.id, { is_discontinued: discontinue });
            await Promise.all([menu.reload(), restaurantItems.reload()]);
            setStatusItem(undefined);
        } catch (error) {
            setStatusError((error as Error).message);
        } finally {
            setIsChangingStatus(false);
        }
    };

    const notFound = (menu.error instanceof ApiError && menu.error.status === 404) || Number.isNaN(menuId);
    if (notFound) {
        return (
            <div className="py-16">
                <EmptyState size="md">
                    <EmptyState.Header>
                        <EmptyState.FeaturedIcon icon={BookOpen01} color="gray" theme="modern" />
                    </EmptyState.Header>
                    <EmptyState.Content>
                        <EmptyState.Title>Menu not found</EmptyState.Title>
                        <EmptyState.Description>It may have been removed, or the link is wrong.</EmptyState.Description>
                    </EmptyState.Content>
                    <EmptyState.Footer>
                        <Button href="/menus" color="secondary" size="md" iconLeading={ArrowLeft}>
                            Back to menus
                        </Button>
                    </EmptyState.Footer>
                </EmptyState>
            </div>
        );
    }

    const m = menu.data;

    return (
        <>
            <Button href="/menus" color="link-gray" size="sm" iconLeading={ArrowLeft} className="mb-6">
                All menus
            </Button>

            {menu.error && (
                <div className="mb-6">
                    <ErrorBanner error={menu.error} onRetry={menu.reload} />
                </div>
            )}

            {/* Header */}
            <div className="mb-8 flex flex-col gap-5 md:flex-row md:items-end md:justify-between">
                <div className="flex items-center gap-4">
                    <FeaturedIcon icon={BookOpen01} color="brand" theme="light" size="xl" />
                    <div className="flex min-w-0 flex-col gap-1">
                        <div className="flex flex-wrap items-center gap-2">
                            <h1 className="text-display-xs font-semibold text-primary">{m?.name ?? "Loading…"}</h1>
                            {m?.brand && (
                                <Badge color="orange" size="md">
                                    {m.brand}
                                </Badge>
                            )}
                        </div>
                        <p className="text-md text-tertiary">
                            {m ? `${plural(items.length, "item")} · ${categories.length} ${categories.length === 1 ? "category" : "categories"}` : " "}
                        </p>
                    </div>
                </div>
                <div className="flex flex-wrap gap-3">
                    <Button color="secondary" size="md" iconLeading={Edit01} isDisabled={!m} onClick={() => openMenuAction("rename")}>
                        Rename menu
                    </Button>
                    <Button color="secondary-destructive" size="md" iconLeading={Trash01} isDisabled={!m} onClick={() => openMenuAction("delete")}>
                        Delete menu
                    </Button>
                    <Button color="tertiary" size="md" iconLeading={FileDownload02} isDisabled={!m} onClick={() => setIsTemplateOpen(true)}>
                        Create / edit CSV
                    </Button>
                    {servingRestaurants.length > 0 ? (
                        <Dropdown.Root>
                            <Button color="secondary" size="md" iconLeading={Download01} iconTrailing={ChevronDown} isDisabled={!m || menuItems.length === 0}>
                                Export CSV
                            </Button>
                            <Dropdown.Popover className="w-64">
                                <Dropdown.Menu aria-label="Export CSV" onAction={(key) => void exportCsv(Number(key))}>
                                    <Dropdown.Section>
                                        <Dropdown.Item id={DEFAULT_MENU} label="Default menu" addon="Template" />
                                    </Dropdown.Section>
                                    <Dropdown.Separator />
                                    <Dropdown.Section>
                                        {servingRestaurants.map((r) => (
                                            <Dropdown.Item key={r.id} id={r.id} label={r.name} />
                                        ))}
                                    </Dropdown.Section>
                                </Dropdown.Menu>
                            </Dropdown.Popover>
                        </Dropdown.Root>
                    ) : (
                        <Button
                            color="secondary"
                            size="md"
                            iconLeading={Download01}
                            isDisabled={!m || menuItems.length === 0}
                            onClick={() => void exportCsv(DEFAULT_MENU)}
                        >
                            Export CSV
                        </Button>
                    )}
                    <Button color="secondary" size="md" iconLeading={Upload01} isDisabled={!m} onClick={() => setIsImportOpen(true)}>
                        Import CSV
                    </Button>
                    <Button size="md" iconLeading={Plus} isDisabled={!m} onClick={openAdd}>
                        Add item
                    </Button>
                </div>
            </div>
            {exportError && <InlineError message={exportError} />}

            {m && menuAction && (
                <FormModal
                    isOpen
                    onOpenChange={(open) => !open && !isSavingMenu && setMenuAction(undefined)}
                    icon={menuAction === "delete" ? Trash01 : Edit01}
                    title={menuAction === "delete" ? `Delete ${m.name}?` : "Rename menu"}
                    description={menuAction === "delete" ? "This menu will be removed from every restaurant that serves it. Past orders will be kept." : undefined}
                    submitLabel={menuAction === "delete" ? "Delete menu" : "Save name"}
                    isDestructive={menuAction === "delete"}
                    isSubmitting={isSavingMenu}
                    isSubmitDisabled={menuAction === "rename" && !menuName.trim()}
                    error={menuActionError}
                    onSubmit={submitMenuAction}
                >
                    {menuAction === "rename" && <Input autoFocus isRequired label="Menu name" value={menuName} onChange={setMenuName} />}
                </FormModal>
            )}

            {m && items.length === 0 ? (
                <div className="rounded-xl bg-primary px-4 py-16 shadow-xs ring-1 ring-secondary">
                    <EmptyState size="md">
                        <EmptyState.Header pattern="grid">
                            <EmptyState.FeaturedIcon icon={BookOpen01} color="gray" theme="modern" />
                        </EmptyState.Header>
                        <EmptyState.Content>
                            <EmptyState.Title>This menu has no active items</EmptyState.Title>
                            <EmptyState.Description>Add items one at a time or fill in a CSV template and import it.</EmptyState.Description>
                        </EmptyState.Content>
                        <EmptyState.Footer className="flex-wrap justify-center">
                            <Button color="secondary" size="md" iconLeading={FileDownload02} onClick={() => setIsTemplateOpen(true)}>
                                Create / edit CSV
                            </Button>
                            <Button color="secondary" size="md" iconLeading={Upload01} onClick={() => setIsImportOpen(true)}>
                                Import CSV
                            </Button>
                            <Button size="md" iconLeading={Plus} onClick={openAdd}>
                                Add item
                            </Button>
                        </EmptyState.Footer>
                    </EmptyState>
                </div>
            ) : (
                <>
                    {/* Filters */}
                    <div className="mb-6 flex flex-col gap-3 md:flex-row md:items-center md:justify-between">
                        <div className="-mx-1 flex gap-1.5 overflow-x-auto p-1">
                            {[ALL, ...categories].map((c) => {
                                const count = c === ALL ? items.length : items.filter((i) => shown(i).category.toLowerCase() === c.toLowerCase()).length;
                                const active = shownCategory === c;
                                return (
                                    <button
                                        key={c}
                                        type="button"
                                        onClick={() => setCategory(c)}
                                        className={cx(
                                            "flex shrink-0 items-center gap-1.5 rounded-lg px-3 py-1.5 text-sm font-semibold transition duration-100 ease-linear",
                                            active
                                                ? "bg-primary text-secondary shadow-xs ring-1 ring-primary"
                                                : "text-quaternary hover:bg-primary_hover hover:text-secondary",
                                        )}
                                    >
                                        {c === ALL ? "All" : c}
                                        <span
                                            className={cx(
                                                "rounded-full px-1.5 text-xs",
                                                active ? "bg-brand-secondary text-brand-secondary" : "bg-secondary text-tertiary",
                                            )}
                                        >
                                            {count}
                                        </span>
                                    </button>
                                );
                            })}
                        </div>
                        <div className="flex w-full flex-col gap-3 sm:flex-row md:w-auto">
                            {servingRestaurants.length > 0 && (
                                <Select
                                    size="sm"
                                    aria-label="Show"
                                    className="sm:w-60"
                                    items={[{ id: DEFAULT_MENU, label: "Default menu" }, ...servingRestaurants.map((r) => ({ id: r.id, label: r.name }))]}
                                    selectedKey={here?.id ?? DEFAULT_MENU}
                                    onSelectionChange={(key) => showRestaurant(Number(key))}
                                >
                                    {(option) => <Select.Item id={option.id}>{option.label}</Select.Item>}
                                </Select>
                            )}
                            <div className="w-full md:w-72">
                                <Input size="sm" icon={SearchLg} placeholder="Search items" aria-label="Search items" value={query} onChange={setQuery} />
                            </div>
                        </div>
                    </div>
                    {here ? (
                        <p className="-mt-3 mb-6 text-sm text-tertiary">
                            {restaurantItems.error
                                ? `Could not load ${here.name}'s items: ${restaurantItems.error.message}`
                                : `Showing ${here.name}'s version of this menu. Add, Edit and Remove start with ${here.name} chosen; highlighted prices are its own.`}
                        </p>
                    ) : (
                        serving.data && (
                            <p className="-mt-3 mb-6 text-sm text-tertiary">
                                {servingRestaurants.length
                                    ? "Showing the default menu, as uploaded. Add, Edit and Remove start with all restaurants chosen. Pick a restaurant to see its own version and stock."
                                    : "No restaurant serves this menu yet, so changes here apply to the menu. Assign it to a restaurant to manage items per restaurant."}
                            </p>
                        )
                    )}
                    {here && hereError && (
                        <div className="-mt-3 mb-6">
                            <InlineError message={hereError} />
                        </div>
                    )}

                    {menu.isLoading && !m ? (
                        <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
                            {Array.from({ length: 4 }, (_, i) => (
                                <div key={i} className="h-28 animate-pulse rounded-xl bg-primary ring-1 ring-secondary" />
                            ))}
                        </div>
                    ) : grouped.length === 0 ? (
                        <p className="rounded-xl bg-primary px-4 py-10 text-center text-sm text-tertiary ring-1 ring-secondary">No items match your search.</p>
                    ) : (
                        <div className="flex flex-col gap-8">
                            {grouped.map((group) => (
                                <section key={group.category}>
                                    <h2 className="mb-3 flex items-center gap-2 text-lg font-semibold text-primary">
                                        {group.category}
                                        <Badge color="gray" size="sm">
                                            {group.items.length}
                                        </Badge>
                                    </h2>
                                    <ul className="grid grid-cols-1 gap-4 md:grid-cols-2">
                                        {group.items.map((item) => (
                                            <ItemCard
                                                key={item.id}
                                                item={item}
                                                onEdit={() => openEdit(item)}
                                                onRemove={() => openStatusChange(item)}
                                                own={here ? ownItems.get(item.id) : undefined}
                                                restaurantName={here?.name}
                                                onStatusChange={(status) => void changeStatusHere(item.id, status)}
                                                isChangingStatus={changingStatus !== undefined}
                                            />
                                        ))}
                                    </ul>
                                </section>
                            ))}
                        </div>
                    )}
                </>
            )}

            {discontinuedItems.length + discontinuedHere.length + offDefault.length > 0 && (
                <details open={discontinuedHere.length + offDefault.length > 0 || undefined} className="mt-8 rounded-xl bg-primary p-4 ring-1 ring-secondary">
                    <summary className="cursor-pointer text-sm font-semibold text-primary">
                        Discontinued items ({discontinuedItems.length + discontinuedHere.length + offDefault.length})
                    </summary>
                    <ul className="mt-2 divide-y divide-secondary">
                        {offDefault.map((item) => (
                            <li key={item.id} className="flex items-start justify-between gap-3 py-3">
                                <div className="flex min-w-0 flex-col gap-1.5">
                                    <p className="flex flex-wrap items-center gap-2 text-sm font-semibold wrap-break-word text-primary">
                                        {item.name}
                                        <Badge color="gray" size="sm">
                                            Off the default menu
                                        </Badge>
                                    </p>
                                    <p className="text-sm text-tertiary">
                                        Restaurants that still have it keep selling it. Restaurants that get this menu later won't.
                                    </p>
                                    <ItemPrices prices={item.prices} />
                                </div>
                                <Button
                                    size="sm"
                                    color="secondary"
                                    className="shrink-0"
                                    aria-label={`Put ${item.name} back on the default menu`}
                                    isDisabled={puttingBack !== undefined}
                                    onClick={() => void putBackOnDefault(item)}
                                >
                                    Put back on default menu
                                </Button>
                            </li>
                        ))}
                        {discontinuedHere.map((item) => {
                            const own = ownItems.get(item.id)!;
                            return (
                                <li key={item.id} className="flex items-start justify-between gap-3 py-3">
                                    <div className="flex min-w-0 flex-col gap-1.5">
                                        <p className="flex flex-wrap items-center gap-2 text-sm font-semibold wrap-break-word text-primary">
                                            {own.name}
                                            <Badge color="gray" size="sm">
                                                Only at {here!.name}
                                            </Badge>
                                        </p>
                                        {own.description && <p className="text-sm wrap-break-word whitespace-pre-wrap text-tertiary">{own.description}</p>}
                                        <ItemPrices prices={item.prices} own={own} />
                                    </div>
                                    <Button
                                        size="sm"
                                        color="secondary"
                                        className="shrink-0"
                                        aria-label={`Make ${own.name} available at ${here!.name}`}
                                        isDisabled={changingStatus !== undefined}
                                        onClick={() => void changeStatusHere(item.id, "available")}
                                    >
                                        Make available
                                    </Button>
                                </li>
                            );
                        })}
                        {discontinuedItems.map((item) => (
                            <li key={item.id} className="flex items-start justify-between gap-3 py-3">
                                <div className="flex min-w-0 flex-col gap-1.5">
                                    <p className="flex flex-wrap items-center gap-2 text-sm font-semibold wrap-break-word text-primary">
                                        {item.name}
                                        {servingRestaurants.length > 0 && (
                                            <Badge color="gray" size="sm">
                                                All restaurants
                                            </Badge>
                                        )}
                                    </p>
                                    <DiscontinuedItemDetails item={item} />
                                </div>
                                <Button
                                    size="sm"
                                    color="secondary"
                                    className="shrink-0"
                                    aria-label={`Restore ${item.name}`}
                                    onClick={() => openStatusChange(item)}
                                >
                                    Restore
                                </Button>
                            </li>
                        ))}
                    </ul>
                </details>
            )}

            {m && statusItem?.menu_id === m.id && (
                <FormModal
                    isOpen
                    onOpenChange={(open) => !open && !isChangingStatus && setStatusItem(undefined)}
                    icon={statusItem.is_discontinued ? RefreshCw01 : Trash01}
                    title={`${statusItem.is_discontinued ? "Restore" : "Remove"} ${statusOwn?.name ?? statusItem.name}?`}
                    description={
                        statusItem.is_discontinued
                            ? `This item will be available again at every location that uses ${m.name}.`
                            : removesFromDefault
                              ? removeNames
                                  ? `It comes off the default menu and is discontinued at ${removeNames}. Other restaurants keep selling it, and restaurants that get ${m.name} later won't have it.`
                                  : `It comes off the default menu only. Every restaurant keeps selling it, and restaurants that get ${m.name} later won't have it.`
                              : removesHere
                                ? `It will be discontinued at ${removeNames || "the restaurants you choose"} and hidden from their billing. Other restaurants keep selling it, and you can make it available again later.`
                                : `This item will be removed from ${m.name} at every location that uses this menu.`
                    }
                    submitLabel={
                        statusItem.is_discontinued
                            ? "Restore item"
                            : removesFromDefault && !removeNames
                              ? "Remove from default menu"
                              : removesHere
                                ? "Remove there"
                                : "Remove everywhere"
                    }
                    isSubmitting={isChangingStatus}
                    error={statusError}
                    isSubmitDisabled={removesHere && isScopeEmpty(removeScope)}
                    onSubmit={changeItemStatus}
                >
                    {/* At a restaurant, Remove discontinues it only there, so there is nothing to choose. */}
                    {!statusItem.is_discontinued && servingRestaurants.length > 0 && !here && (
                        <RestaurantScope
                            label="Remove from"
                            allLabel={`All restaurants (remove from ${m.name})`}
                            restaurants={servingRestaurants}
                            value={removeScope}
                            onChange={setRemoveScope}
                            isDisabled={isChangingStatus}
                            withDefault
                            defaultHint="Takes it off the default menu. Restaurants you don't choose keep selling it; restaurants that get this menu later won't have it."
                        />
                    )}
                    {!statusItem.is_discontinued && servingRestaurants.length > 0 && removeScope.all && (
                        <RestaurantPriceList
                            restaurants={servingRestaurants}
                            versions={removeVersions.data}
                            isLoading={removeVersions.isLoading}
                            error={removeVersions.error?.message}
                        />
                    )}
                    {statusItem.is_discontinued && <DiscontinuedItemDetails item={statusItem} />}
                </FormModal>
            )}

            {m && (
                <>
                    <MenuItemModal
                        isOpen={isItemModalOpen}
                        onOpenChange={setIsItemModalOpen}
                        menuId={m.id}
                        item={editing}
                        categories={menuCategories}
                        onSaved={reloadAll}
                        restaurants={servingRestaurants}
                        viewRestaurantId={here?.id}
                        restaurantItem={editing && here ? ownItems.get(editing.id) : undefined}
                    />
                    <TemplateModal isOpen={isTemplateOpen} onOpenChange={setIsTemplateOpen} items={items} menuId={m.id} />
                    <ImportItemsModal
                        isOpen={isImportOpen}
                        onOpenChange={setIsImportOpen}
                        menu={m}
                        items={menuItems}
                        restaurants={servingRestaurants}
                        restaurantId={here?.id}
                        onImported={reloadAll}
                    />
                </>
            )}
        </>
    );
};
