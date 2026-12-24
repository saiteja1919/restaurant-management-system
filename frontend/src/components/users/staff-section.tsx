import type { PropsWithChildren } from "react";
import { ChevronDown } from "@untitledui/icons";

export const StaffSection = ({ title, children }: PropsWithChildren<{ title: string }>) => (
    <details open className="group rounded-xl bg-primary shadow-xs ring-1 ring-secondary">
        <summary className="cursor-pointer list-none rounded-xl px-4 py-4 outline-focus-ring hover:bg-primary_hover focus-visible:outline-2 sm:px-5 [&::-webkit-details-marker]:hidden">
            <h2 className="flex items-center justify-between gap-3 text-md font-semibold text-primary">
                {title}
                <ChevronDown aria-hidden="true" className="size-5 shrink-0 text-fg-quaternary transition-transform group-open:rotate-180" />
            </h2>
        </summary>
        <div className="space-y-4 border-t border-secondary p-4 sm:p-5">{children}</div>
    </details>
);
