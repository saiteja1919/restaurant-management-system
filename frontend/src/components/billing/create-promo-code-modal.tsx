import { useState } from "react";
import { Tag01 } from "@untitledui/icons";
import { Input } from "@/components/base/input/input";
import { NativeSelect } from "@/components/base/select/select-native";
import { FormModal } from "@/components/feedback/form-modal";
import { ApiError, api, type Restaurant } from "@/lib/api";
import { preparePromoCode, type PromoCodeFieldErrors, type PromoCodeFields, type PromoCodeType } from "@/lib/promo-code";

interface CreatePromoCodeModalProps {
    onClose: () => void;
    onCreated: (code: string) => void;
    restaurants?: Restaurant[];
    fixedRestaurant?: Restaurant;
}

const restaurantLabel = (restaurant: Restaurant) => `${restaurant.name} · ${restaurant.location}`;

export const CreatePromoCodeModal = ({ onClose, onCreated, restaurants = [], fixedRestaurant }: CreatePromoCodeModalProps) => {
    const [type, setType] = useState<PromoCodeType>("flat");
    const [restaurantId, setRestaurantId] = useState<number>();
    const [fields, setFields] = useState<PromoCodeFields>({ code: "", description: "", discount: "", percentage: "", minimum_bill: "", maximum_discount: "" });
    const [isSubmitting, setIsSubmitting] = useState(false);
    const [fieldErrors, setFieldErrors] = useState<PromoCodeFieldErrors>({});
    const [error, setError] = useState<string>();

    const inputProps = (field: keyof PromoCodeFields) => ({
        isRequired: true,
        isDisabled: isSubmitting,
        isInvalid: Boolean(fieldErrors[field]),
        hint: fieldErrors[field],
        value: fields[field],
        onChange: (value: string) => {
            setFields((current) => ({ ...current, [field]: value }));
            setFieldErrors((current) => ({ ...current, [field]: undefined }));
            setError(undefined);
        },
    });

    const submit = async () => {
        if (isSubmitting) return;
        setError(undefined);

        const result = preparePromoCode(type, fields, fixedRestaurant?.id ?? restaurantId);
        if ("fieldErrors" in result) {
            setFieldErrors(result.fieldErrors);
            return;
        }

        setFieldErrors({});
        setIsSubmitting(true);
        try {
            const promo = await api.createPromoCode(result.input);
            onCreated(promo.code);
            onClose();
        } catch (err) {
            if (err instanceof ApiError && Object.keys(err.fieldErrors).length) {
                setFieldErrors(err.fieldErrors);
            } else {
                setError(err instanceof Error ? err.message : "Could not create the promo code.");
            }
        } finally {
            setIsSubmitting(false);
        }
    };

    return (
        <FormModal
            isOpen
            onOpenChange={(open) => {
                if (!open && !isSubmitting) onClose();
            }}
            icon={Tag01}
            title="Create a promo code"
            submitLabel="Create promo code"
            isSubmitting={isSubmitting}
            error={error}
            onSubmit={submit}
        >
            <Input autoFocus autoComplete="off" label="Promo code" placeholder="e.g. LUNCH50" {...inputProps("code")} />
            <Input label="Description (optional)" placeholder="e.g. Lunch special" {...inputProps("description")} isRequired={false} />
            {fixedRestaurant ? (
                <Input label="Restaurant" value={restaurantLabel(fixedRestaurant)} isReadOnly />
            ) : (
                <NativeSelect
                    label="Restaurant"
                    value={restaurantId ?? ""}
                    disabled={isSubmitting}
                    options={[
                        { value: "", label: "All restaurants" },
                        ...restaurants.map((restaurant) => ({ value: String(restaurant.id), label: restaurantLabel(restaurant) })),
                    ]}
                    onChange={(event) => {
                        const value = event.currentTarget.value;
                        setRestaurantId(value ? Number(value) : undefined);
                        setError(undefined);
                    }}
                />
            )}
            <NativeSelect
                label="Discount type"
                value={type}
                disabled={isSubmitting}
                options={[
                    { value: "flat", label: "Flat discount" },
                    { value: "percentage", label: "Percentage discount" },
                ]}
                onChange={(event) => {
                    setType(event.target.value === "percentage" ? "percentage" : "flat");
                    setFieldErrors({});
                    setError(undefined);
                }}
            />
            {type === "flat" ? (
                <Input key="discount" label="Flat discount (₹)" inputMode="decimal" placeholder="e.g. 50.00" {...inputProps("discount")} />
            ) : (
                <Input key="percentage" label="Percentage (%)" inputMode="decimal" placeholder="e.g. 10" {...inputProps("percentage")} />
            )}
            <Input
                label={type === "flat" ? "Minimum bill (₹, optional)" : "Minimum bill (₹)"}
                inputMode="decimal"
                placeholder="e.g. 200.00"
                {...inputProps("minimum_bill")}
                isRequired={type === "percentage"}
            />
            {type === "percentage" && (
                <Input label="Maximum discount (₹)" inputMode="decimal" placeholder="e.g. 50.00" {...inputProps("maximum_discount")} />
            )}
        </FormModal>
    );
};
