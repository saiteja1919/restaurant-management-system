import { useState } from "react";
import { ArrowRight, BookOpen01, Building02, Check, Grid01, MarkerPin01, Plus, Tag01 } from "@untitledui/icons";
import { Link } from "react-router";
import { Badge } from "@/components/base/badges/badges";
import { Button } from "@/components/base/buttons/button";
import { CreatePromoCodeModal } from "@/components/billing/create-promo-code-modal";
import { ErrorBanner } from "@/components/feedback/error-banner";
import { PageHeader } from "@/components/layout/page-header";
import { StatCard, StatCardSkeleton } from "@/components/layout/stat-card";
import { CreateMenuModal } from "@/components/menus/create-menu-modal";
import { CreateRestaurantModal } from "@/components/restaurants/create-restaurant-modal";
import { RestaurantAvatar } from "@/components/restaurants/restaurant-avatar";
import { loadCatalog } from "@/lib/menu-catalog";
import { useAsync } from "@/lib/use-async";

const plural = (n: number, word: string) => `${n} ${word}${n === 1 ? "" : "s"}`;

export const Dashboard = () => {
    const { data, error, isLoading, reload } = useAsync(loadCatalog);
    const [isAddingRestaurant, setIsAddingRestaurant] = useState(false);
    const [isAddingMenu, setIsAddingMenu] = useState(false);
    const [isAddingPromoCode, setIsAddingPromoCode] = useState(false);
    const [createdPromoCode, setCreatedPromoCode] = useState<string>();

    const restaurants = data?.restaurants ?? [];
    const totalTables = restaurants.reduce((sum, r) => sum + r.table_count, 0);
    const locations = new Set(restaurants.map((r) => r.location.trim().toLowerCase())).size;
    const recent = [...restaurants].reverse().slice(0, 5);

    return (
        <>
            <PageHeader
                title="Welcome back"
                description="An overview of your restaurants, tables and menus."
                actions={
                    <>
                        <Button color="secondary" size="md" iconLeading={Tag01} onClick={() => setIsAddingPromoCode(true)}>
                            Create promo code
                        </Button>
                        <Button color="secondary" size="md" iconLeading={BookOpen01} onClick={() => setIsAddingMenu(true)}>
                            New menu
                        </Button>
                        <Button size="md" iconLeading={Plus} onClick={() => setIsAddingRestaurant(true)}>
                            Add restaurant
                        </Button>
                    </>
                }
            />

            <div role="status">
                {createdPromoCode && (
                    <p className="mb-6 rounded-lg bg-success-primary px-4 py-3 text-sm text-success-primary [overflow-wrap:anywhere]">
                        Promo code <strong>{createdPromoCode}</strong> created.
                    </p>
                )}
            </div>

            {error && (
                <div className="mb-6">
                    <ErrorBanner error={error} onRetry={reload} />
                </div>
            )}

            <div className="grid grid-cols-2 gap-3 sm:gap-4 xl:grid-cols-4">
                {isLoading && !data ? (
                    Array.from({ length: 4 }, (_, i) => <StatCardSkeleton key={i} />)
                ) : (
                    <>
                        <StatCard label="Restaurants" value={restaurants.length} icon={Building02} hint="Registered locations" />
                        <StatCard label="Locations" value={locations} icon={MarkerPin01} hint="Distinct areas served" />
                        <StatCard label="Tables" value={totalTables} icon={Grid01} hint="Across all restaurants" />
                        <StatCard label="Menus" value={data?.menus.length ?? 0} icon={BookOpen01} hint="Shared across locations" />
                    </>
                )}
            </div>

            <div className="mt-8 grid grid-cols-1 gap-6 lg:grid-cols-5">
                <section className="rounded-xl bg-primary shadow-xs ring-1 ring-secondary lg:col-span-3">
                    <div className="flex items-center justify-between border-b border-secondary px-5 py-4">
                        <div>
                            <h2 className="text-md font-semibold text-primary">Recent restaurants</h2>
                            <p className="text-sm text-tertiary">The latest locations you added.</p>
                        </div>
                        <Button href="/restaurants" color="link-color" size="sm" iconTrailing={ArrowRight}>
                            View all
                        </Button>
                    </div>
                    {recent.length === 0 ? (
                        <div className="flex flex-col items-center gap-3 px-5 py-12 text-center">
                            <p className="text-sm text-tertiary">{isLoading ? "Loading…" : "No restaurants yet. Add your first location to get started."}</p>
                        </div>
                    ) : (
                        <ul className="divide-y divide-secondary">
                            {recent.map((r) => (
                                <li key={r.id}>
                                    <Link
                                        to={`/restaurants/${r.id}`}
                                        className="flex items-center gap-3 px-5 py-3.5 transition duration-100 ease-linear hover:bg-primary_hover"
                                    >
                                        <RestaurantAvatar name={r.name} />
                                        <div className="min-w-0 flex-1">
                                            <p className="truncate text-sm font-semibold text-primary">{r.name}</p>
                                            <p className="truncate text-sm text-tertiary">{r.location}</p>
                                        </div>
                                        <span className="max-sm:hidden">
                                            <Badge color="gray" size="sm">
                                                {plural(r.table_count, "table")}
                                            </Badge>
                                        </span>
                                        <Badge color="brand" size="sm">
                                            {plural(data?.menusByRestaurant.get(r.id)?.length ?? 0, "menu")}
                                        </Badge>
                                    </Link>
                                </li>
                            ))}
                        </ul>
                    )}
                </section>

                <section className="flex flex-col gap-4 rounded-xl bg-primary p-5 shadow-xs ring-1 ring-secondary lg:col-span-2">
                    <div>
                        <h2 className="text-md font-semibold text-primary">Getting set up</h2>
                        <p className="text-sm text-tertiary">Three steps before you take your first order.</p>
                    </div>
                    <ol className="flex flex-col gap-3">
                        {[
                            { done: restaurants.length > 0, title: "Add a restaurant", text: "Name, location and table count." },
                            { done: (data?.menus.length ?? 0) > 0, title: "Create a menu", text: "Menus can be shared between locations." },
                            {
                                done: [...(data?.menusByRestaurant.values() ?? [])].some((m) => m.length > 0),
                                title: "Assign menus",
                                text: "Choose what each location serves.",
                            },
                        ].map((step, i) => (
                            <li key={step.title} className="flex gap-3 rounded-lg p-3 ring-1 ring-secondary">
                                <span
                                    className={
                                        step.done
                                            ? "flex size-6 shrink-0 items-center justify-center rounded-full bg-brand-solid text-xs font-semibold text-white"
                                            : "flex size-6 shrink-0 items-center justify-center rounded-full bg-secondary text-xs font-semibold text-tertiary ring-1 ring-secondary"
                                    }
                                >
                                    {step.done ? <Check className="size-3.5" aria-hidden="true" /> : i + 1}
                                </span>
                                <div>
                                    <p className="text-sm font-semibold text-secondary">{step.title}</p>
                                    <p className="text-sm text-tertiary">{step.text}</p>
                                </div>
                            </li>
                        ))}
                    </ol>
                </section>
            </div>

            <CreateRestaurantModal isOpen={isAddingRestaurant} onOpenChange={setIsAddingRestaurant} onCreated={() => void reload()} />
            <CreateMenuModal isOpen={isAddingMenu} onOpenChange={setIsAddingMenu} onCreated={() => void reload()} />
            {isAddingPromoCode && (
                <CreatePromoCodeModal restaurants={restaurants} onClose={() => setIsAddingPromoCode(false)} onCreated={setCreatedPromoCode} />
            )}
        </>
    );
};
