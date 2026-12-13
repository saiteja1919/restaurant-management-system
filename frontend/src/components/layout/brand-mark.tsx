import { Building07 } from "@untitledui/icons";
import { cx } from "@/utils/cx";
import { branding } from "@/lib/branding";

export const BrandMark = ({ className }: { className?: string }) => (
    <div className={cx("flex items-center gap-2.5", className)}>
        <div className="flex size-8 items-center justify-center rounded-lg bg-brand-solid shadow-xs">
            <Building07 className="size-5 text-white" aria-hidden="true" />
        </div>
        <div className="flex flex-col leading-tight">
            <span className="text-md font-semibold text-primary">{branding.name}</span>
            <span className="text-xs text-tertiary">{branding.description}</span>
        </div>
    </div>
);
