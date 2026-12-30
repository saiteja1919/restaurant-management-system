import { useState } from "react";
import { Edit01 } from "@untitledui/icons";
import { Input } from "@/components/base/input/input";
import { FormModal } from "@/components/feedback/form-modal";
import { ApiError, type BillCharges, api } from "@/lib/api";

/** Blank optional inputs clear the charge; preserve exact decimal amounts. */
export const normalizeOptionalCharge = (input: string): string | undefined => {
    const value = input.trim();
    if (!value) return "0.00";
    if (!/^\d+(?:\.\d{1,2})?$/.test(value)) return undefined;
    const [rupees, paise = ""] = value.split(".");
    const normalized = `${rupees.replace(/^0+(?=\d)/, "")}.${paise.padEnd(2, "0")}`;
    return BigInt(normalized.replace(".", "")) <= 9223372036854775807n ? normalized : undefined;
};

export const BillChargesModal = ({ orderId, isTakeaway, charges, onClose, onSaved }: {
    orderId: number;
    isTakeaway: boolean;
    charges: BillCharges;
    onClose: () => void;
    onSaved: () => void;
}) => {
    const [packaging, setPackaging] = useState(charges.packaging_charge === "0.00" ? "" : charges.packaging_charge);
    const [delivery, setDelivery] = useState(charges.delivery_charge === "0.00" ? "" : charges.delivery_charge);
    const [isSubmitting, setIsSubmitting] = useState(false);
    const [error, setError] = useState<string>();
    const [fieldErrors, setFieldErrors] = useState<Record<string, string>>({});
    const packagingCharge = normalizeOptionalCharge(packaging);
    const deliveryCharge = isTakeaway ? normalizeOptionalCharge(delivery) : "0.00";
    const invalidMessage = "Enter a nonnegative rupee amount with up to two decimal places, within the supported range.";

    const save = async () => {
        if (isSubmitting || packagingCharge === undefined || deliveryCharge === undefined) return;
        setIsSubmitting(true);
        setError(undefined);
        setFieldErrors({});
        try {
            await api.setOrderCharges(orderId, { packaging_charge: packagingCharge, delivery_charge: deliveryCharge });
            onSaved();
            onClose();
        } catch (err) {
            setError((err as Error).message);
            if (err instanceof ApiError) setFieldErrors(err.fieldErrors);
        } finally {
            setIsSubmitting(false);
        }
    };

    return (
        <FormModal
            isOpen
            onOpenChange={(open) => !open && !isSubmitting && onClose()}
            icon={Edit01}
            title="Additional charges"
            description="Enter amounts in rupees. Leave blank for no charge."
            submitLabel="Save charges"
            isSubmitting={isSubmitting}
            isSubmitDisabled={packagingCharge === undefined || deliveryCharge === undefined}
            error={error}
            onSubmit={() => void save()}
        >
            <Input
                label="Packaging charges (optional)" inputMode="decimal" placeholder="0.00"
                value={packaging} onChange={(value) => { setPackaging(value); setFieldErrors({}); }} isDisabled={isSubmitting}
                isInvalid={packagingCharge === undefined || !!fieldErrors.packaging_charge}
                hint={packagingCharge === undefined ? invalidMessage : fieldErrors.packaging_charge}
            />
            {isTakeaway && (
                <Input
                    label="Delivery charges (optional)" inputMode="decimal" placeholder="0.00"
                    value={delivery} onChange={(value) => { setDelivery(value); setFieldErrors({}); }} isDisabled={isSubmitting}
                    isInvalid={deliveryCharge === undefined || !!fieldErrors.delivery_charge}
                    hint={deliveryCharge === undefined ? invalidMessage : fieldErrors.delivery_charge}
                />
            )}
        </FormModal>
    );
};
