import type { FC } from "react";
import { FeaturedIcon } from "@/components/foundations/featured-icon/featured-icon";

interface StatCardProps {
    label: string;
    value: number | string;
    icon: FC<{ className?: string }>;
    hint?: string;
}

export const StatCard = ({ label, value, icon, hint }: StatCardProps) => (
    <div className="flex flex-col gap-2 rounded-xl bg-primary p-4 shadow-xs ring-1 ring-secondary sm:gap-4 sm:p-5">
        <div className="flex items-center justify-between gap-2">
            <p className="text-sm font-medium text-tertiary">{label}</p>
            <FeaturedIcon icon={icon} color="gray" theme="modern" size="md" className="max-sm:hidden" />
        </div>
        <div className="flex flex-col gap-1">
            <p className="text-display-xs font-semibold text-primary tabular-nums sm:text-display-sm">{value}</p>
            {hint && <p className="text-sm text-tertiary max-sm:hidden">{hint}</p>}
        </div>
    </div>
);

export const StatCardSkeleton = () => <div className="h-20 sm:h-36 animate-pulse rounded-xl bg-primary ring-1 ring-secondary" />;
