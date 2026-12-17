import { useState } from "react";
import { ExpenseReports } from "@/components/billing/expense-reports";
import { ErrorBanner } from "@/components/feedback/error-banner";
import { PageHeader } from "@/components/layout/page-header";
import { api } from "@/lib/api";
import { useAsync } from "@/lib/use-async";

export const ExpenseReportsPage = () => {
    const { data: restaurants, error, reload } = useAsync(() => api.listRestaurants(true));
    const [isExpanded, setIsExpanded] = useState(true);
    const locationLabels = new Map(restaurants?.map((restaurant) => [restaurant.id, `${restaurant.name} · ${restaurant.location}`]));

    return (
        <>
            <PageHeader title="Expense reports" />
            {error && <div className="mb-4"><ErrorBanner error={error} onRetry={reload} /></div>}
            <ExpenseReports locationLabels={locationLabels} isAdmin isExpanded={isExpanded} onToggle={() => setIsExpanded((expanded) => !expanded)} />
        </>
    );
};
