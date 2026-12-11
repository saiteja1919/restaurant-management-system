import { useMemo, useState } from "react";
import { ArrowLeft, BookOpen01, Download01, Edit01, FileDownload02, Image01, Plus, RefreshCw01, SearchLg, Trash01, Upload01 } from "@untitledui/icons";
import { useParams } from "react-router";
import { EmptyState } from "@/components/application/empty-state/empty-state";
import { Badge } from "@/components/base/badges/badges";
import { Button } from "@/components/base/buttons/button";
import { ButtonUtility } from "@/components/base/buttons/button-utility";
import { Input } from "@/components/base/input/input";
import { ErrorBanner } from "@/components/feedback/error-banner";
import { FormModal } from "@/components/feedback/form-modal";
import { FeaturedIcon } from "@/components/foundations/featured-icon/featured-icon";
import { ImportItemsModal, exportFileName } from "@/components/menus/import-items-modal";
import { MenuItemModal } from "@/components/menus/menu-item-modal";
import { TemplateModal } from "@/components/menus/template-builder";
import { ApiError, type MenuItem, api } from "@/lib/api";
import { formatRupees, plural } from "@/lib/format";
import { downloadCsv, itemsToCsv } from "@/lib/menu-items-csv";
import { useAsync } from "@/lib/use-async";
import { cx } from "@/utils/cx";

const ALL = "__all__";

const ItemPrices = ({ prices, className }: { prices: MenuItem["prices"]; className?: string }) => (
    <div className={cx("flex flex-wrap gap-1.5", className)}>
        {Object.entries(prices).map(([label, amount]) => (
            <span key={label} className="inline-flex items-center gap-1 rounded-md bg-secondary px-2 py-0.5 text-xs ring-1 ring-secondary ring-inset">
                {label !== "standard" && <span className="text-tertiary">{label}</span>}
                <span className="font-semibold text-primary tabular-nums">{formatRupees(amount)}</span>
            </span>
        ))}
    </div>
);

const DiscontinuedItemDetails = ({ item }: { item: MenuItem }) => (
    <>
        {item.description && <p className="text-sm wrap-break-word whitespace-pre-wrap text-tertiary">{item.description}</p>}
        <ItemPrices prices={item.prices} />
    </>
);

const ItemCard = ({ item, onEdit, onRemove }: { item: MenuItem; onEdit: () => void; onRemove: () => void }) => {
    const [imageFailed, setImageFailed] = useState(false);
    const showImage = item.image_url && !imageFailed;

    return (
        <li className="group flex gap-4 rounded-xl bg-primary p-4 shadow-xs ring-1 ring-secondary transition duration-100 ease-linear hover:ring-primary">
            <div className="flex size-20 shrink-0 items-center justify-center overflow-hidden rounded-lg bg-secondary ring-1 ring-secondary">
                {showImage ? (
                    <img src={item.image_url!} alt="" className="size-full object-cover" onError={() => setImageFailed(true)} />
                ) : (
                    <Image01 className="size-6 text-fg-quaternary" aria-hidden="true" />
                )}
            </div>
            <div className="flex min-w-0 flex-1 flex-col gap-2">
                <div className="flex items-start justify-between gap-2">
                    <div className="min-w-0">
                        <p className="truncate text-md font-semibold text-primary">{item.name}</p>
                        {item.description && <p className="line-clamp-2 text-sm text-tertiary">{item.description}</p>}
                    </div>
                    <div className="flex shrink-0 gap-1">
                        <ButtonUtility size="xs" color="tertiary" icon={Edit01} tooltip="Edit item" onClick={onEdit} />
                        <ButtonUtility size="xs" color="tertiary" icon={Trash01} tooltip={`Remove ${item.name}`} onClick={onRemove} />
                    </div>
                </div>
                <ItemPrices prices={item.prices} className="mt-auto" />
            </div>
        </li>
    );
};

export const MenuDetail = () => {
    const menuId = Number(useParams().menuId);
    const menu = useAsync(() => api.getMenu(menuId, true), [menuId]);

    const [query, setQuery] = useState("");
    const [category, setCategory] = useState(ALL);
    const [editing, setEditing] = useState<MenuItem | undefined>();
    const [statusItem, setStatusItem] = useState<MenuItem>();
    const [isChangingStatus, setIsChangingStatus] = useState(false);
    const [statusError, setStatusError] = useState<string>();
    const [isItemModalOpen, setIsItemModalOpen] = useState(false);
    const [isImportOpen, setIsImportOpen] = useState(false);
    const [isTemplateOpen, setIsTemplateOpen] = useState(false);

    const items = useMemo(() => menu.data?.items.filter((item) => !item.is_discontinued) ?? [], [menu.data]);
    const discontinuedItems = menu.data?.items.filter((item) => item.is_discontinued) ?? [];
    const categories = useMemo(() => {
        const seen = new Map<string, string>();
        for (const i of items) if (!seen.has(i.category.toLowerCase())) seen.set(i.category.toLowerCase(), i.category);
        return [...seen.values()];
    }, [items]);

    const grouped = useMemo(() => {
        const q = query.trim().toLowerCase();
        const visible = items.filter(
            (i) =>
                (category === ALL || i.category.toLowerCase() === category.toLowerCase()) &&
                (!q || i.name.toLowerCase().includes(q) || (i.description ?? "").toLowerCase().includes(q)),
        );
        return categories.map((c) => ({ category: c, items: visible.filter((i) => i.category.toLowerCase() === c.toLowerCase()) })).filter((g) => g.items.length);
    }, [items, categories, category, query]);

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
        setStatusItem(item);
    };
    const changeItemStatus = async () => {
        if (!statusItem || isChangingStatus) return;
        const discontinue = !statusItem.is_discontinued;
        setIsChangingStatus(true);
        setStatusError(undefined);
        try {
            await api.updateMenuItem(statusItem.id, { is_discontinued: discontinue });
            if (discontinue && category !== ALL && !items.some((item) => item.id !== statusItem.id && item.category.toLowerCase() === category.toLowerCase())) {
                setCategory(ALL);
            }
            await menu.reload();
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
                        <p className="text-md text-tertiary">{m ? `${plural(items.length, "item")} · ${categories.length} ${categories.length === 1 ? "category" : "categories"}` : " "}</p>
                    </div>
                </div>
                <div className="flex flex-wrap gap-3">
                    <Button color="tertiary" size="md" iconLeading={FileDownload02} isDisabled={!m} onClick={() => setIsTemplateOpen(true)}>
                        Create / edit CSV
                    </Button>
                    <Button
                        color="secondary"
                        size="md"
                        iconLeading={Download01}
                        isDisabled={!m || items.length === 0}
                        onClick={() => m && downloadCsv(exportFileName(m.name), itemsToCsv(items))}
                    >
                        Export CSV
                    </Button>
                    <Button color="secondary" size="md" iconLeading={Upload01} isDisabled={!m} onClick={() => setIsImportOpen(true)}>
                        Import CSV
                    </Button>
                    <Button size="md" iconLeading={Plus} isDisabled={!m} onClick={openAdd}>
                        Add item
                    </Button>
                </div>
            </div>

            {m && items.length === 0 ? (
                <div className="rounded-xl bg-primary px-4 py-16 shadow-xs ring-1 ring-secondary">
                    <EmptyState size="md">
                        <EmptyState.Header pattern="grid">
                            <EmptyState.FeaturedIcon icon={BookOpen01} color="gray" theme="modern" />
                        </EmptyState.Header>
                        <EmptyState.Content>
                            <EmptyState.Title>This menu has no active items</EmptyState.Title>
                            <EmptyState.Description>
                                Add items one at a time or fill in a CSV template and import it.
                            </EmptyState.Description>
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
                        <div className="-mx-1 flex gap-1.5 overflow-x-auto px-1 pb-1">
                            {[ALL, ...categories].map((c) => {
                                const count = c === ALL ? items.length : items.filter((i) => i.category.toLowerCase() === c.toLowerCase()).length;
                                const active = category === c;
                                return (
                                    <button
                                        key={c}
                                        type="button"
                                        onClick={() => setCategory(c)}
                                        className={cx(
                                            "flex shrink-0 items-center gap-1.5 rounded-lg px-3 py-1.5 text-sm font-semibold transition duration-100 ease-linear",
                                            active ? "bg-primary text-secondary shadow-xs ring-1 ring-primary" : "text-quaternary hover:bg-primary_hover hover:text-secondary",
                                        )}
                                    >
                                        {c === ALL ? "All" : c}
                                        <span className={cx("rounded-full px-1.5 text-xs", active ? "bg-brand-secondary text-brand-secondary" : "bg-secondary text-tertiary")}>
                                            {count}
                                        </span>
                                    </button>
                                );
                            })}
                        </div>
                        <div className="w-full md:w-72">
                            <Input size="sm" icon={SearchLg} placeholder="Search items" aria-label="Search items" value={query} onChange={setQuery} />
                        </div>
                    </div>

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
                                            <ItemCard key={item.id} item={item} onEdit={() => openEdit(item)} onRemove={() => openStatusChange(item)} />
                                        ))}
                                    </ul>
                                </section>
                            ))}
                        </div>
                    )}
                </>
            )}

            {discontinuedItems.length > 0 && (
                <details className="mt-8 rounded-xl bg-primary p-4 ring-1 ring-secondary">
                    <summary className="cursor-pointer text-sm font-semibold text-primary">Discontinued items</summary>
                    <ul className="mt-2 divide-y divide-secondary">
                        {discontinuedItems.map((item) => (
                            <li key={item.id} className="flex items-start justify-between gap-3 py-3">
                                <div className="flex min-w-0 flex-col gap-1.5">
                                    <p className="text-sm font-semibold wrap-break-word text-primary">{item.name}</p>
                                    <DiscontinuedItemDetails item={item} />
                                </div>
                                <Button size="sm" color="secondary" className="shrink-0" aria-label={`Restore ${item.name}`} onClick={() => openStatusChange(item)}>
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
                    title={`${statusItem.is_discontinued ? "Restore" : "Remove"} ${statusItem.name}?`}
                    description={statusItem.is_discontinued
                        ? `This item will be available again at every location that uses ${m.name}.`
                        : `This item will be removed from ${m.name} at every location that uses this menu.`}
                    submitLabel={statusItem.is_discontinued ? "Restore item" : "Remove item"}
                    isSubmitting={isChangingStatus}
                    error={statusError}
                    onSubmit={changeItemStatus}
                >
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
                        categories={categories}
                        onSaved={() => void menu.reload()}
                    />
                    <TemplateModal isOpen={isTemplateOpen} onOpenChange={setIsTemplateOpen} items={items} menuId={m.id} />
                    <ImportItemsModal isOpen={isImportOpen} onOpenChange={setIsImportOpen} menu={m} items={items} onImported={() => void menu.reload()} />
                </>
            )}
        </>
    );
};
