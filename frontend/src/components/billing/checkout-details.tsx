import type { CheckoutAttribution } from "@/lib/api";

const checkoutDate = new Intl.DateTimeFormat(undefined, { dateStyle: "medium", timeStyle: "short" });

export const CheckoutDetails = ({ checkout }: { checkout: CheckoutAttribution }) => {
    const { checked_out_at, checked_out_by } = checkout;
    if (!checked_out_at) return null;

    return (
        <p className="break-words text-sm text-tertiary">
            Billed {checked_out_by && <>by {checked_out_by} · </>}
            <time dateTime={checked_out_at}>{checkoutDate.format(new Date(checked_out_at))}</time>
        </p>
    );
};
