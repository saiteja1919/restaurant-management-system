import { useEffect, useState } from "react";
import { Plus, Trash01, Receipt } from "@untitledui/icons";
import { Button } from "@/components/base/buttons/button";
import { ButtonUtility } from "@/components/base/buttons/button-utility";
import { Input } from "@/components/base/input/input";
import { Label } from "@/components/base/input/label";
import { TextArea } from "@/components/base/textarea/textarea";
import { FormModal } from "@/components/feedback/form-modal";
import { ApiError, type MenuItem, api } from "@/lib/api";
import { validatePrices } from "@/lib/menu-items-csv";
import { cx } from "@/utils/cx";

interface PortionRow {
    key: number;
    label: string;
    amount: string;
}

interface MenuItemModalProps {
    isOpen: boolean;
    onOpenChange: (isOpen: boolean) => void;
    menuId: number;
    /** When set, the modal edits this item instead of adding a new one. */
    item?: MenuItem;
    /** Categories already used on this menu, offered as quick picks. */
    categories: string[];
    onSaved: (item: MenuItem) => void;
}

let nextKey = 1;
const row = (label = "", amount = ""): PortionRow => ({ key: nextKey++, label, amount });

export const MenuItemModal = ({ isOpen, onOpenChange, menuId, item, categories, onSaved }: MenuItemModalProps) => {
    const [name, setName] = useState("");
    const [category, setCategory] = useState("");
    const [description, setDescription] = useState("");
    const [imageUrl, setImageUrl] = useState("");
    const [portions, setPortions] = useState<PortionRow[]>([row("standard")]);
    const [isSubmitting, setIsSubmitting] = useState(false);
    const [error, setError] = useState<string>();
    const [fieldErrors, setFieldErrors] = useState<Record<string, string>>({});

    useEffect(() => {
        if (!isOpen) return;
        setName(item?.name ?? "");
        setCategory(item?.category ?? "");
        setDescription(item?.description ?? "");
        setImageUrl(item?.image_url ?? "");
        setPortions(item ? Object.entries(item.prices).map(([label, amount]) => row(label, amount)) : [row("standard")]);
        setError(undefined);
        setFieldErrors({});
    }, [isOpen, item]);

    const updatePortion = (key: number, patch: Partial<PortionRow>) => setPortions((rows) => rows.map((r) => (r.key === key ? { ...r, ...patch } : r)));
    const usePreset = (labels: string[]) => setPortions(labels.map((label) => row(label)));

    const submit = async () => {
        const { prices, errors } = validatePrices(portions.map((p) => [p.label, p.amount]));
        if (errors.length) {
            setFieldErrors({ prices: errors[0] });
            return;
        }

        const payload = {
            name,
            category,
            description: description.trim() || null,
            image_url: imageUrl.trim() || null,
            prices,
        };

        setIsSubmitting(true);
        setError(undefined);
        setFieldErrors({});
        try {
            const saved = item ? await api.updateMenuItem(item.id, payload) : await api.addMenuItem(menuId, payload);
            onSaved(saved);
            onOpenChange(false);
        } catch (err) {
            const apiError = err as ApiError;
            if (Object.keys(apiError.fieldErrors ?? {}).length) setFieldErrors(apiError.fieldErrors);
            else setError(apiError.message);
        } finally {
            setIsSubmitting(false);
        }
    };

    const quickCategories = categories.filter((c) => c.toLowerCase() !== category.trim().toLowerCase()).slice(0, 6);

    return (
        <FormModal
            isOpen={isOpen}
            onOpenChange={onOpenChange}
            icon={Receipt}
            title={item ? `Edit ${item.name}` : "Add a menu item"}
            description={item ? "Changes apply everywhere this menu is served." : "Give the item a category and a price for each portion size."}
            submitLabel={item ? "Save changes" : "Add item"}
            isSubmitting={isSubmitting}
            isSubmitDisabled={!name.trim() || !category.trim()}
            error={error}
            onSubmit={submit}
            width="lg"
        >
            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
                <Input
                    autoFocus
                    isRequired
                    label="Item name"
                    placeholder="e.g. Paneer Tikka"
                    value={name}
                    onChange={setName}
                    isInvalid={!!fieldErrors.name}
                    hint={fieldErrors.name && "Enter an item name"}
                />
                <div className="flex flex-col gap-1.5">
                    <Input
                        isRequired
                        label="Category"
                        placeholder="e.g. Starters"
                        value={category}
                        onChange={setCategory}
                        isInvalid={!!fieldErrors.category}
                        hint={fieldErrors.category && "Enter a category"}
                    />
                    {quickCategories.length > 0 && (
                        <div className="flex flex-wrap gap-1.5">
                            {quickCategories.map((c) => (
                                <button
                                    key={c}
                                    type="button"
                                    onClick={() => setCategory(c)}
                                    className="rounded-md bg-primary px-2 py-0.5 text-xs font-medium text-secondary ring-1 ring-primary transition duration-100 ease-linear ring-inset hover:bg-primary_hover"
                                >
                                    {c}
                                </button>
                            ))}
                        </div>
                    )}
                </div>
            </div>

            {/* Portion prices */}
            <div className="flex flex-col gap-2">
                <div className="flex flex-wrap items-center justify-between gap-2">
                    <Label isRequired>Portion prices</Label>
                    <div className="flex gap-1.5">
                        <Button type="button" size="xs" color="tertiary" onClick={() => usePreset(["standard"])}>
                            Single price
                        </Button>
                        <Button type="button" size="xs" color="tertiary" onClick={() => usePreset(["Half", "Full"])}>
                            Half / Full
                        </Button>
                        <Button type="button" size="xs" color="tertiary" onClick={() => usePreset(["30 ml", "60 ml", "90 ml"])}>
                            30 / 60 / 90 ml
                        </Button>
                    </div>
                </div>

                <div className={cx("flex flex-col gap-2 rounded-xl bg-secondary p-3", fieldErrors.prices && "ring-1 ring-error_subtle")}>
                    {portions.map((p, index) => (
                        <div key={p.key} className="flex items-start gap-2">
                            <Input
                                size="sm"
                                aria-label={`Portion ${index + 1} label`}
                                placeholder="e.g. Half, 330 ml"
                                value={p.label}
                                onChange={(label) => updatePortion(p.key, { label })}
                                className="flex-1"
                            />
                            <Input
                                size="sm"
                                aria-label={`Portion ${index + 1} price in rupees`}
                                placeholder="₹ 0.00"
                                inputMode="decimal"
                                value={p.amount}
                                onChange={(amount) => updatePortion(p.key, { amount })}
                                className="w-32 shrink-0"
                            />
                            <ButtonUtility
                                size="sm"
                                color="tertiary"
                                icon={Trash01}
                                tooltip="Remove portion"
                                isDisabled={portions.length === 1}
                                onClick={() => setPortions((rows) => rows.filter((r) => r.key !== p.key))}
                            />
                        </div>
                    ))}
                    <Button type="button" size="sm" color="link-color" iconLeading={Plus} className="self-start" onClick={() => setPortions((r) => [...r, row()])}>
                        Add portion
                    </Button>
                </div>
                <p className={cx("text-sm", fieldErrors.prices ? "text-error-primary" : "text-tertiary")}>
                    {fieldErrors.prices ?? "Rupees with up to 2 decimals. Leave the label blank for a single “standard” price."}
                </p>
            </div>

            <TextArea label="Description" placeholder="Optional — what's in it, spice level, allergens…" rows={3} value={description} onChange={setDescription} />
            <Input label="Image URL" placeholder="Optional, https://…" value={imageUrl} onChange={setImageUrl} />
        </FormModal>
    );
};
