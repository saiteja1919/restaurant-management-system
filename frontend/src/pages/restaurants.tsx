import { useMemo, useState } from "react";
import { Building02, ChevronRight, MarkerPin01, Plus, SearchLg } from "@untitledui/icons";
import { useNavigate } from "react-router";
import { EmptyState } from "@/components/application/empty-state/empty-state";
import { Table, TableCard } from "@/components/application/table/table";
import { Badge } from "@/components/base/badges/badges";
import { Button } from "@/components/base/buttons/button";
import { Input } from "@/components/base/input/input";
import { ErrorBanner } from "@/components/feedback/error-banner";
import { PageHeader } from "@/components/layout/page-header";
import { CreateRestaurantModal } from "@/components/restaurants/create-restaurant-modal";
import { RestaurantAvatar } from "@/components/restaurants/restaurant-avatar";
import { loadCatalog } from "@/lib/menu-catalog";
import { useAsync } from "@/lib/use-async";

export const Restaurants = () => {
    const navigate = useNavigate();
    const { data, error, isLoading, reload } = useAsync(loadCatalog);
    const [query, setQuery] = useState("");
    const [isAdding, setIsAdding] = useState(false);

    const restaurants = useMemo(() => {
        const q = query.trim().toLowerCase();
        const all = data?.restaurants ?? [];
        return q ? all.filter((r) => r.name.toLowerCase().includes(q) || r.location.toLowerCase().includes(q)) : all;
    }, [data, query]);

    const total = data?.restaurants.length ?? 0;

    return (
        <>
            <PageHeader
                title="Restaurants"
                description="Every location you own, with its tables and assigned menus."
                actions={
                    <Button size="md" iconLeading={Plus} onClick={() => setIsAdding(true)}>
                        Add restaurant
                    </Button>
                }
            />

            {error && (
                <div className="mb-6">
                    <ErrorBanner error={error} onRetry={reload} />
                </div>
            )}

            <TableCard.Root>
                <TableCard.Header
                    title="All restaurants"
                    badge={`${total} ${total === 1 ? "location" : "locations"}`}
                    description="Select a restaurant to manage its menus."
                    contentTrailing={
                        <div className="w-full md:w-72">
                            <Input size="sm" icon={SearchLg} placeholder="Search name or location" aria-label="Search restaurants" value={query} onChange={setQuery} />
                        </div>
                    }
                />

                {restaurants.length === 0 ? (
                    <div className="px-4 py-16">
                        <EmptyState size="md">
                            <EmptyState.Header pattern="circle">
                                <EmptyState.FeaturedIcon icon={query ? SearchLg : Building02} color="gray" theme="modern" />
                            </EmptyState.Header>
                            <EmptyState.Content>
                                <EmptyState.Title>{isLoading ? "Loading restaurants…" : query ? "No restaurants found" : "No restaurants yet"}</EmptyState.Title>
                                {!isLoading && (
                                    <EmptyState.Description>
                                        {query ? `Nothing matches “${query}”. Try a different name or area.` : "Add your first location to start assigning menus."}
                                    </EmptyState.Description>
                                )}
                            </EmptyState.Content>
                            {!isLoading && (
                                <EmptyState.Footer>
                                    {query ? (
                                        <Button color="secondary" size="md" onClick={() => setQuery("")}>
                                            Clear search
                                        </Button>
                                    ) : (
                                        <Button size="md" iconLeading={Plus} onClick={() => setIsAdding(true)}>
                                            Add restaurant
                                        </Button>
                                    )}
                                </EmptyState.Footer>
                            )}
                        </EmptyState>
                    </div>
                ) : (
                    <Table aria-label="Restaurants" onRowAction={(key) => navigate(`/restaurants/${key}`)}>
                        <Table.Header>
                            <Table.Head id="name" label="Restaurant" isRowHeader className="w-full" />
                            <Table.Head id="location" label="Location" className="max-md:hidden" />
                            <Table.Head id="tables" label="Tables" className="max-sm:hidden" />
                            <Table.Head id="menus" label="Menus" />
                            <Table.Head id="open" className="max-sm:hidden" />
                        </Table.Header>
                        <Table.Body items={restaurants}>
                            {(r) => (
                                <Table.Row id={r.id} className="cursor-pointer">
                                    <Table.Cell>
                                        <div className="flex items-center gap-3">
                                            <RestaurantAvatar name={r.name} />
                                            <div className="min-w-0">
                                                <p className="truncate text-sm font-semibold text-primary">{r.name}</p>
                                                <p className="text-sm text-tertiary max-md:hidden">#{r.id}</p>
                                                <p className="truncate text-sm text-tertiary md:hidden">{r.location}</p>
                                            </div>
                                        </div>
                                    </Table.Cell>
                                    <Table.Cell className="max-md:hidden">
                                        <span className="flex items-center gap-1.5 whitespace-nowrap">
                                            <MarkerPin01 className="size-4 text-fg-quaternary" aria-hidden="true" />
                                            {r.location}
                                        </span>
                                    </Table.Cell>
                                    <Table.Cell className="max-sm:hidden">
                                        <Badge color="gray" size="sm">
                                            {r.table_count}
                                        </Badge>
                                    </Table.Cell>
                                    <Table.Cell>
                                        {(data?.menusByRestaurant.get(r.id)?.length ?? 0) > 0 ? (
                                            <Badge color="brand" size="sm">
                                                {data?.menusByRestaurant.get(r.id)?.length} assigned
                                            </Badge>
                                        ) : (
                                            <Badge color="warning" size="sm">
                                                None
                                            </Badge>
                                        )}
                                    </Table.Cell>
                                    <Table.Cell className="max-sm:hidden">
                                        <ChevronRight className="size-5 text-fg-quaternary" aria-hidden="true" />
                                    </Table.Cell>
                                </Table.Row>
                            )}
                        </Table.Body>
                    </Table>
                )}
            </TableCard.Root>

            <CreateRestaurantModal
                isOpen={isAdding}
                onOpenChange={setIsAdding}
                onCreated={(r) => {
                    void reload();
                    navigate(`/restaurants/${r.id}`);
                }}
            />
        </>
    );
};
