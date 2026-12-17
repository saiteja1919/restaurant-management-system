import type { CheckoutAttribution } from "@/lib/api";
import { cx } from "@/utils/cx";

const checkoutDate = new Intl.DateTimeFormat(undefined, { dateStyle: "medium", timeStyle: "short" });

export const CheckoutDetails = ({ checkout, separateLines }: { checkout: CheckoutAttribution; separateLines?: boolean }) => {
    const { checked_out_at, checked_out_by } = checkout;
    if (!checked_out_at) return null;

    const separateNameAndDate = separateLines && !!checked_out_by;
    return (
        <p className={cx("break-words text-sm text-tertiary", separateLines && "print:text-xs")}>
            {checked_out_by ? `Billed by ${checked_out_by}` : "Billed"}
            {!separateNameAndDate && (checked_out_by ? " · " : " ")}
            <time className={separateNameAndDate ? "block" : undefined} dateTime={checked_out_at}>
                {checkoutDate.format(new Date(checked_out_at))}
            </time>
        </p>
    );
};
