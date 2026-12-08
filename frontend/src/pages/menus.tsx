import { useMemo, useState } from "react";
import { BookOpen01, FileDownload02, InfoCircle, Plus, SearchLg } from "@untitledui/icons";
import { Link, useNavigate } from "react-router";
import { EmptyState } from "@/components/application/empty-state/empty-state";
import { Table, TableCard } from "@/components/application/table/table";
import { Badge } from "@/components/base/badges/badges";
import { Button } from "@/components/base/buttons/button";
import { Input } from "@/components/base/input/input";
import { ErrorBanner } from "@/components/feedback/error-banner";
import { FeaturedIcon } from "@/components/foundations/featured-icon/featured-icon";
import { PageHeader } from "@/components/layout/page-header";
import { CreateMenuModal } from "@/components/menus/create-menu-modal";
import { TemplateModal } from "@/components/menus/template-builder";
import { loadCatalog } from "@/lib/menu-catalog";
import { useAsync } from "@/lib/use-async";

export const Menus = () => {
    const navigate = useNavigate();
    const { data, error, isLoading, reload } = useAsync(loadCatalog);
    const [query, setQuery] = useState("");
    const [isCreating, setIsCreating] = useState(false);
    const [isTemplateOpen, setIsTemplateOpen] = useState(false);

    const menus = useMemo(() => {
        const q = query.trim().toLowerCase();
        const all = data?.menus ?? [];
        return q ? all.filter((m) => m.name.toLowerCase().includes(q) || (m.brand ?? "").toLowerCase().includes(q)) : all;
    }, [data, query]);

    const total = data?.menus.length ?? 0;

    return (
        <>
            <PageHeader
                title="Menus"
                description="Create menus once and share them across your locations."
                actions={
                    <>
                        <Button color="secondary" size="md" iconLeading={FileDownload02} onClick={() => setIsTemplateOpen(true)}>
                            Create / edit CSV
                        </Button>
                        <Button size="md" iconLeading={Plus} onClick={() => setIsCreating(true)}>
                            Create menu
                        </Button>
                    </>
                }
            />

            {error && (
                <div className="mb-6">
                    <ErrorBanner error={error} onRetry={reload} />
                </div>
            )}

            <TableCard.Root>
                <TableCard.Header
                    title="Menu catalog"
                    badge={`${total} ${total === 1 ? "menu" : "menus"}`}
                    description="Open a menu to manage its items. Assign menus from a restaurant's page."
                    contentTrailing={
                        <div className="w-full md:w-72">
                            <Input size="sm" icon={SearchLg} placeholder="Search name or brand" aria-label="Search menus" value={query} onChange={setQuery} />
                        </div>
                    }
                />

                {menus.length === 0 ? (
                    <div className="px-4 py-16">
                        <EmptyState size="md">
                            <EmptyState.Header pattern="circle">
                                <EmptyState.FeaturedIcon icon={query ? SearchLg : BookOpen01} color="gray" theme="modern" />
                            </EmptyState.Header>
                            <EmptyState.Content>
                                <EmptyState.Title>{isLoading ? "Loading menus…" : query ? "No menus found" : "No menus yet"}</EmptyState.Title>
                                {!isLoading && (
                                    <EmptyState.Description>
                                        {query ? `Nothing matches “${query}”.` : "Create a menu, then assign it to one or more restaurants."}
                                    </EmptyState.Description>
                                )}
                            </EmptyState.Content>
                            {!isLoading && !query && (
                                <EmptyState.Footer>
                                    <Button size="md" iconLeading={Plus} onClick={() => setIsCreating(true)}>
                                        Create menu
                                    </Button>
                                </EmptyState.Footer>
                            )}
                        </EmptyState>
                    </div>
                ) : (
                    <Table aria-label="Menus" onRowAction={(key) => navigate(`/menus/${key}`)}>
                        <Table.Header>
                            <Table.Head id="name" label="Menu" isRowHeader className="w-full" />
                            <Table.Head id="items" label="Items" className="max-sm:hidden" />
                            <Table.Head id="brand" label="Brand" className="max-md:hidden" />
                            <Table.Head id="restaurants" label="Served at" />
                        </Table.Header>
                        <Table.Body items={menus}>
                            {(menu) => (
                                <Table.Row id={menu.id} className="cursor-pointer">
                                    <Table.Cell>
                                        <div className="flex items-center gap-3">
                                            <FeaturedIcon icon={BookOpen01} color="brand" theme="light" size="md" />
                                            <div>
                                                <p className="text-sm font-semibold text-primary">{menu.name}</p>
                                                <p className="text-sm text-tertiary">{menu.brand ? <span className="md:hidden">{menu.brand} · </span> : null}#{menu.id}</p>
                                            </div>
                                        </div>
                                    </Table.Cell>
                                    <Table.Cell className="max-sm:hidden">
                                        <Badge color="gray" size="sm">
                                            {menu.itemCount}
                                        </Badge>
                                    </Table.Cell>
                                    <Table.Cell className="max-md:hidden">
                                        {menu.brand ? (
                                            <Badge color="orange" size="sm">
                                                {menu.brand}
                                            </Badge>
                                        ) : (
                                            <span className="text-quaternary">—</span>
                                        )}
                                    </Table.Cell>
                                    <Table.Cell>
                                        {menu.restaurants.length === 0 ? (
                                            <Badge color="warning" size="sm">
                                                Not assigned
                                            </Badge>
                                        ) : (
                                            <div className="flex min-w-40 flex-wrap gap-1.5 md:min-w-56">
                                                {menu.restaurants.map((r) => (
                                                    <Link key={r.id} to={`/restaurants/${r.id}`} className="rounded-md outline-focus-ring focus-visible:outline-2">
                                                        <Badge color="gray" size="sm">
                                                            {r.name}
                                                        </Badge>
                                                    </Link>
                                                ))}
                                            </div>
                                        )}
                                    </Table.Cell>
                                </Table.Row>
                            )}
                        </Table.Body>
                    </Table>
                )}
            </TableCard.Root>

            <div className="mt-4 flex items-start gap-2 text-sm text-tertiary">
                <InfoCircle className="mt-0.5 size-4 shrink-0 text-fg-quaternary" aria-hidden="true" />
                <p>
                    The API has no “list all menus” endpoint yet, so this catalog shows menus assigned to any restaurant plus unassigned menus created in this
                    browser.
                </p>
            </div>

            <TemplateModal isOpen={isTemplateOpen} onOpenChange={setIsTemplateOpen} />
            <CreateMenuModal isOpen={isCreating} onOpenChange={setIsCreating} onCreated={() => void reload()} />
        </>
    );
};
