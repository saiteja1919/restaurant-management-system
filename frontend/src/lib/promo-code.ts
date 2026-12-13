import type { PromoCode } from "@/lib/api";

export type PromoCodeType = "flat" | "percentage";

export interface PromoCodeFields {
    code: string;
    discount: string;
    percentage: string;
    minimum_bill: string;
    maximum_discount: string;
}

export type PromoCodeFieldErrors = Partial<Record<keyof PromoCodeFields, string>>;

const rupeeAmount = /^\d+(?:\.\d{1,2})?$/;
const decimal = /^\d+(?:\.\d+)?$/;
const nonzero = /[1-9]/;

export const preparePromoCode = (
    type: PromoCodeType,
    fields: PromoCodeFields,
    restaurantId?: number,
): { input: PromoCode } | { fieldErrors: PromoCodeFieldErrors } => {
    const code = fields.code.trim();
    const minimumBill = fields.minimum_bill.trim();
    const scope = restaurantId === undefined ? {} : { restaurant_id: restaurantId };
    const fieldErrors: PromoCodeFieldErrors = {};
    if (!code) fieldErrors.code = "Enter a promo code.";
    if ((type === "percentage" || minimumBill) && !rupeeAmount.test(minimumBill)) {
        fieldErrors.minimum_bill = "Enter a nonnegative rupee amount with up to two decimal places.";
    }

    let input: PromoCode;
    if (type === "flat") {
        const discount = fields.discount.trim();
        if (!rupeeAmount.test(discount) || !nonzero.test(discount)) {
            fieldErrors.discount = "Enter a positive rupee amount with up to two decimal places.";
        }
        input = { code, discount, ...scope, ...(minimumBill && { minimum_bill: minimumBill }) };
    } else {
        const percentage = fields.percentage.trim();
        const maximumDiscount = fields.maximum_discount.trim();
        const [whole, fractional = ""] = percentage.split(".");
        const wholePercent = Number(whole);

        if (percentage && !decimal.test(percentage)) {
            fieldErrors.percentage = "Enter a numeric percentage.";
        } else if (!nonzero.test(percentage) || wholePercent > 100 || (wholePercent === 100 && nonzero.test(fractional))) {
            fieldErrors.percentage = "Enter a percentage greater than 0 and at most 100.";
        }
        if (!rupeeAmount.test(maximumDiscount) || !nonzero.test(maximumDiscount)) {
            fieldErrors.maximum_discount = "Enter a positive rupee amount with up to two decimal places.";
        }

        input = { code, type, percentage, minimum_bill: minimumBill, maximum_discount: maximumDiscount, ...scope };
    }

    return Object.keys(fieldErrors).length ? { fieldErrors } : { input };
};
