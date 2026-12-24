import { Building02, ChevronRight, MarkerPin01 } from "@untitledui/icons";
import { Link } from "react-router";
import { EmptyState } from "@/components/application/empty-state/empty-state";
import { Badge } from "@/components/base/badges/badges";
import { ErrorBanner } from "@/components/feedback/error-banner";
import { PageHeader } from "@/components/layout/page-header";
import { RestaurantAvatar } from "@/components/restaurants/restaurant-avatar";
import { api } from "@/lib/api";
import { plural } from "@/lib/format";
import { useAsync } from "@/lib/use-async";
import { useAuth } from "@/providers/auth-provider";

/** A captain's home: the restaurants allocated to them. */
export const MyRestaurants = () => {
    const { user } = useAuth();
    const { data, error, isLoading, reload } = useAsync(api.listRestaurants);

    return (
        <>
            <PageHeader title={`Hello, ${user?.name}`} description="The restaurants allocated to you." />
            {error && <ErrorBanner error={error} onRetry={reload} />}
            {!error && !data?.length && (
                <div className="rounded-xl bg-primary px-4 py-16 shadow-xs ring-1 ring-secondary">
                    <EmptyState size="md">
                        <EmptyState.Header pattern="circle">
                            <EmptyState.FeaturedIcon icon={Building02} color="gray" theme="modern" />
                        </EmptyState.Header>
                        <EmptyState.Content>
                            <EmptyState.Title>{isLoading ? "Loading restaurants…" : "No restaurants yet"}</EmptyState.Title>
                            {!isLoading && <EmptyState.Description>Ask an admin to allocate a restaurant to you.</EmptyState.Description>}
                        </EmptyState.Content>
                    </EmptyState>
                </div>
            )}
            <ul className="grid grid-cols-1 gap-4 md:grid-cols-2">
                {data?.map((r) => (
                    <li key={r.id}>
                        <Link
                            to={`/restaurants/${r.id}/tables`}
                            className="flex items-center gap-4 rounded-xl bg-primary p-5 shadow-xs ring-1 ring-secondary outline-focus-ring transition duration-100 ease-linear hover:ring-primary focus-visible:outline-2"
                        >
                            <RestaurantAvatar name={r.name} size="lg" />
                            <div className="min-w-0 flex-1">
                                <p className="truncate text-md font-semibold text-primary">{r.name}</p>
                                <p className="flex items-center gap-1 text-sm text-tertiary">
                                    <MarkerPin01 className="size-4 shrink-0 text-fg-quaternary" aria-hidden="true" />
                                    <span className="truncate">{r.location}</span>
                                </p>
                            </div>
                            <Badge color="gray" size="sm">
                                {plural(r.table_count, "table")}
                            </Badge>
                            <ChevronRight className="size-5 shrink-0 text-fg-quaternary" aria-hidden="true" />
                        </Link>
                        <Link to={`/attendance?restaurant=${r.id}`} className="mt-2 inline-flex rounded-md px-2 py-1 text-sm font-medium text-brand-secondary outline-focus-ring hover:underline focus-visible:outline-2">
                            View attendance<span className="sr-only"> for {r.name}</span>
                        </Link>
                    </li>
                ))}
            </ul>
        </>
    );
};
