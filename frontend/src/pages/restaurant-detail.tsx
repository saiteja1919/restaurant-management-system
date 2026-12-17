import { useMemo, useState } from "react";
import { ArrowLeft, BookOpen01, Edit01, Grid01, Link01, MarkerPin01, Plus, Receipt, Tag01, Trash01 } from "@untitledui/icons";
import { Link, useNavigate, useParams } from "react-router";
import { EmptyState } from "@/components/application/empty-state/empty-state";
import { Badge } from "@/components/base/badges/badges";
import { Button } from "@/components/base/buttons/button";
import { ButtonUtility } from "@/components/base/buttons/button-utility";
import { CreatePromoCodeModal } from "@/components/billing/create-promo-code-modal";
import { ErrorBanner } from "@/components/feedback/error-banner";
import { FormModal } from "@/components/feedback/form-modal";
import { FeaturedIcon } from "@/components/foundations/featured-icon/featured-icon";
import { StatCard } from "@/components/layout/stat-card";
import { AssignMenuModal } from "@/components/menus/assign-menu-modal";
import { CreateMenuModal } from "@/components/menus/create-menu-modal";
import { RestaurantModal } from "@/components/restaurants/restaurant-modal";
import { RestaurantAvatar } from "@/components/restaurants/restaurant-avatar";
import { ApiError, type Menu, api } from "@/lib/api";
import { loadCatalog } from "@/lib/menu-catalog";
import { useAsync } from "@/lib/use-async";

export const RestaurantDetail = () => {
    const restaurantId = Number(useParams().restaurantId);
    const navigate = useNavigate();

    const restaurant = useAsync(() => api.getRestaurant(restaurantId), [restaurantId]);
    const menus = useAsync(() => api.listRestaurantMenus(restaurantId), [restaurantId]);
    const catalog = useAsync(loadCatalog);

    const [isAssigning, setIsAssigning] = useState(false);
    const [isCreating, setIsCreating] = useState(false);
    const [isEditing, setIsEditing] = useState(false);
    const [isDeleteOpen, setIsDeleteOpen] = useState(false);
    const [isDeleting, setIsDeleting] = useState(false);
    const [deleteError, setDeleteError] = useState<string>();
    const [promoRestaurantId, setPromoRestaurantId] = useState<number>();
    const [createdPromo, setCreatedPromo] = useState<{ code: string; restaurantId: number }>();
    const [unassigningMenuId, setUnassigningMenuId] = useState<number>();
    const [unassignError, setUnassignError] = useState<ApiError>();

    const assignedIds = useMemo(() => new Set((menus.data ?? []).map((m) => m.id)), [menus.data]);
    const sharedWith = (menuId: number) =>
        catalog.data?.menus.find((m) => m.id === menuId)?.restaurants.filter((r) => r.id !== restaurantId) ?? [];

    const refresh = () => Promise.all([menus.reload(), catalog.reload()]);

    const deleteRestaurant = async () => {
        setIsDeleting(true);
        setDeleteError(undefined);
        try {
            await api.deleteRestaurant(restaurantId);
            void navigate("/restaurants", { replace: true });
        } catch (error) {
            setDeleteError((error as Error).message);
        } finally {
            setIsDeleting(false);
        }
    };

    const createAndAssign = async (menu: Menu) => {
        await api.assignMenu(restaurantId, menu.id);
        await refresh();
    };

    const unassignMenu = async (menuId: number) => {
        setUnassigningMenuId(menuId);
        setUnassignError(undefined);
        try {
            await api.unassignMenu(restaurantId, menuId);
            await refresh();
        } catch (error) {
            setUnassignError(error as ApiError);
        } finally {
            setUnassigningMenuId(undefined);
        }
    };

    const notFound = restaurant.error instanceof ApiError && restaurant.error.status === 404;

    if (notFound || Number.isNaN(restaurantId)) {
        return (
            <div className="py-16">
                <EmptyState size="md">
                    <EmptyState.Header>
                        <EmptyState.FeaturedIcon color="gray" theme="modern" />
                    </EmptyState.Header>
                    <EmptyState.Content>
                        <EmptyState.Title>Restaurant not found</EmptyState.Title>
                        <EmptyState.Description>It may have been removed, or the link is wrong.</EmptyState.Description>
                    </EmptyState.Content>
                    <EmptyState.Footer>
                        <Button href="/restaurants" color="secondary" size="md" iconLeading={ArrowLeft}>
                            Back to restaurants
                        </Button>
                    </EmptyState.Footer>
                </EmptyState>
            </div>
        );
    }

    const r = restaurant.data;
    const assigned = menus.data ?? [];

    return (
        <>
            <Button href="/restaurants" color="link-gray" size="sm" iconLeading={ArrowLeft} className="mb-6">
                All restaurants
            </Button>

            {restaurant.error && !notFound && (
                <div className="mb-6">
                    <ErrorBanner error={restaurant.error} onRetry={restaurant.reload} />
                </div>
            )}

            {/* Header card */}
            <div className="overflow-hidden rounded-2xl bg-primary shadow-xs ring-1 ring-secondary">
                <div className="h-28 bg-linear-to-r from-brand-600 via-brand-500 to-brand-400" />
                <div className="px-5 pb-6 md:px-8">
                    <div className="-mt-10 w-max rounded-full bg-primary p-1 shadow-lg">
                        {r ? <RestaurantAvatar name={r.name} size="xl" /> : <div className="size-14 animate-pulse rounded-full bg-secondary" />}
                    </div>
                    <div className="mt-4 flex flex-col gap-5 md:flex-row md:items-end md:justify-between">
                        <div className="flex min-w-0 flex-col gap-1">
                            <h1 className="text-display-xs font-semibold text-primary">{r?.name ?? "Loading…"}</h1>
                            {r && (
                                <p className="flex items-center gap-1.5 text-md text-tertiary">
                                    <MarkerPin01 className="size-4 text-fg-quaternary" aria-hidden="true" />
                                    {r.location}
                                </p>
                            )}
                        </div>
                        <div className="flex flex-wrap gap-3">
                            <Button color="secondary" size="md" iconLeading={Edit01} onClick={() => setIsEditing(true)} isDisabled={!r}>
                                Edit
                            </Button>
                            <Button color="secondary" size="md" iconLeading={Receipt} href={`/restaurants/${restaurantId}/tables`}>
                                Tables & billing
                            </Button>
                            <Button
                                color="secondary"
                                size="md"
                                iconLeading={Tag01}
                                onClick={() => setPromoRestaurantId(restaurantId)}
                                isDisabled={r?.id !== restaurantId}
                            >
                                Create promo code
                            </Button>
                            <Button color="secondary" size="md" iconLeading={Plus} onClick={() => setIsCreating(true)} isDisabled={!r}>
                                New menu
                            </Button>
                            <Button size="md" iconLeading={Link01} onClick={() => setIsAssigning(true)} isDisabled={!r}>
                                Assign menu
                            </Button>
                            <Button
                                color="secondary-destructive"
                                size="md"
                                iconLeading={Trash01}
                                onClick={() => {
                                    setDeleteError(undefined);
                                    setIsDeleteOpen(true);
                                }}
                                isDisabled={!r}
                            >
                                Delete restaurant
                            </Button>
                        </div>
                    </div>
                </div>
            </div>

            <div role="status">
                {createdPromo?.restaurantId === restaurantId && (
                    <p className="mt-6 rounded-lg bg-success-primary px-4 py-3 text-sm text-success-primary [overflow-wrap:anywhere]">
                        Promo code <strong>{createdPromo.code}</strong> created.
                    </p>
                )}
            </div>

            <div className="mt-6 grid grid-cols-3 gap-3 sm:gap-4">
                <StatCard label="Tables" value={r?.table_count ?? "–"} icon={Grid01} hint="Available for dine-in" />
                <StatCard label="Menus assigned" value={menus.isLoading && !menus.data ? "–" : assigned.length} icon={BookOpen01} hint="Served at this location" />
                <StatCard label="Restaurant ID" value={r ? `#${r.id}` : "–"} icon={Tag01} hint="Used by the API" />
            </div>

            {/* Menus */}
            <section className="mt-8">
                <div className="mb-4 flex items-end justify-between gap-4">
                    <div>
                        <h2 className="text-lg font-semibold text-primary">Menus</h2>
                        <p className="text-sm text-tertiary">What guests can order at this location.</p>
                    </div>
                </div>

                {menus.error && <ErrorBanner error={menus.error} onRetry={menus.reload} />}
                {unassignError && <ErrorBanner error={unassignError} />}

                {!menus.error && assigned.length === 0 ? (
                    <div className="rounded-xl bg-primary px-4 py-14 shadow-xs ring-1 ring-secondary">
                        <EmptyState size="sm">
                            <EmptyState.Header pattern="grid">
                                <EmptyState.FeaturedIcon icon={BookOpen01} color="gray" theme="modern" />
                            </EmptyState.Header>
                            <EmptyState.Content>
                                <EmptyState.Title>{menus.isLoading ? "Loading menus…" : "No menus assigned yet"}</EmptyState.Title>
                                {!menus.isLoading && (
                                    <EmptyState.Description>Assign an existing menu or create a new one for this location.</EmptyState.Description>
                                )}
                            </EmptyState.Content>
                            {!menus.isLoading && (
                                <EmptyState.Footer>
                                    <Button color="secondary" size="md" iconLeading={Plus} onClick={() => setIsCreating(true)}>
                                        New menu
                                    </Button>
                                    <Button size="md" iconLeading={Link01} onClick={() => setIsAssigning(true)}>
                                        Assign menu
                                    </Button>
                                </EmptyState.Footer>
                            )}
                        </EmptyState>
                    </div>
                ) : (
                    <ul className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-3">
                        {assigned.map((menu) => {
                            const others = sharedWith(menu.id);
                            return (
                                <li key={menu.id} className="relative min-w-0 rounded-xl bg-primary shadow-xs ring-1 ring-secondary transition duration-100 ease-linear hover:ring-primary">
                                    <Link to={`/menus/${menu.id}?restaurant=${restaurantId}`} className="flex h-full flex-col gap-4 rounded-xl p-5 outline-focus-ring focus-visible:outline-2">
                                        <div className="flex items-start justify-between gap-3 pr-10">
                                            <FeaturedIcon icon={BookOpen01} color="brand" theme="light" size="md" />
                                            {menu.brand && (
                                                <Badge color="orange" size="sm" className="min-w-0">
                                                    <span className="truncate">{menu.brand}</span>
                                                </Badge>
                                            )}
                                        </div>
                                        <div>
                                            <p className="text-md font-semibold text-primary">{menu.name}</p>
                                            <p className="text-sm text-tertiary">Menu #{menu.id}</p>
                                        </div>
                                        <p className="mt-auto border-t border-secondary pt-3 text-sm text-tertiary">
                                            {others.length === 0
                                                ? "Only served here"
                                                : `Also at ${others
                                                      .slice(0, 2)
                                                      .map((o) => o.name)
                                                      .join(", ")}${others.length > 2 ? ` +${others.length - 2}` : ""}`}
                                        </p>
                                    </Link>
                                    <ButtonUtility
                                        className="absolute top-5 right-5"
                                        size="sm"
                                        color="tertiary"
                                        icon={Trash01}
                                        tooltip={`Remove ${menu.name} from this restaurant`}
                                        isDisabled={unassigningMenuId !== undefined}
                                        onClick={() => void unassignMenu(menu.id)}
                                    />
                                </li>
                            );
                        })}
                    </ul>
                )}
            </section>

            {r && (
                <>
                    <FormModal
                        isOpen={isDeleteOpen}
                        onOpenChange={(open) => !isDeleting && setIsDeleteOpen(open)}
                        icon={Trash01}
                        title={`Delete ${r.name}?`}
                        description="This location will close for new orders. Past orders and invoices will stay available."
                        submitLabel="Delete restaurant"
                        isDestructive
                        isSubmitting={isDeleting}
                        error={deleteError}
                        onSubmit={deleteRestaurant}
                    />
                    <RestaurantModal
                        isOpen={isEditing}
                        onOpenChange={setIsEditing}
                        restaurant={r}
                        onSaved={() => void restaurant.reload()}
                    />
                    <AssignMenuModal
                        isOpen={isAssigning}
                        onOpenChange={setIsAssigning}
                        restaurant={r}
                        menus={catalog.data?.menus ?? []}
                        assignedIds={assignedIds}
                        onAssigned={() => void refresh()}
                        onCreateNew={() => {
                            setIsAssigning(false);
                            setIsCreating(true);
                        }}
                    />
                    <CreateMenuModal isOpen={isCreating} onOpenChange={setIsCreating} restaurantName={r.name} onCreated={createAndAssign} />
                    {promoRestaurantId === restaurantId && r.id === restaurantId && (
                        <CreatePromoCodeModal
                            fixedRestaurant={r}
                            onClose={() => setPromoRestaurantId(undefined)}
                            onCreated={(code) => setCreatedPromo({ code, restaurantId })}
                        />
                    )}
                </>
            )}
        </>
    );
};
