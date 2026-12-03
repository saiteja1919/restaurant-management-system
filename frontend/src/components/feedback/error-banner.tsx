import { AlertCircle, RefreshCw01 } from "@untitledui/icons";
import { Button } from "@/components/base/buttons/button";
import { FeaturedIcon } from "@/components/foundations/featured-icon/featured-icon";

interface ErrorBannerProps {
    error: Error;
    onRetry?: () => void;
}

export const ErrorBanner = ({ error, onRetry }: ErrorBannerProps) => (
    <div role="alert" className="flex flex-col gap-4 rounded-xl bg-primary p-4 shadow-xs ring-1 ring-error_subtle sm:flex-row sm:items-center">
        <FeaturedIcon icon={AlertCircle} color="error" theme="light" size="md" />
        <div className="flex flex-1 flex-col">
            <p className="text-sm font-semibold text-primary">Something went wrong</p>
            <p className="text-sm text-tertiary">{error.message}</p>
        </div>
        {onRetry && (
            <Button size="sm" color="secondary" iconLeading={RefreshCw01} onClick={onRetry}>
                Try again
            </Button>
        )}
    </div>
);

export const InlineError = ({ message }: { message?: string }) =>
    message ? (
        <div role="alert" className="flex items-start gap-2 rounded-lg bg-error-primary px-3 py-2.5 text-sm text-error-primary">
            <AlertCircle className="mt-0.5 size-4 shrink-0" aria-hidden="true" />
            <span>{message}</span>
        </div>
    ) : null;
