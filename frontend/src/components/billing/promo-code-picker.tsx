import { Input } from "@/components/base/input/input";
import { Select } from "@/components/base/select/select";
import { ErrorBanner } from "@/components/feedback/error-banner";
import { api } from "@/lib/api";
import { formatPromoConditions } from "@/lib/promo-code";
import { useAsync } from "@/lib/use-async";

export const PromoCodePicker = ({ orderId, value, isDisabled, onChange }: {
    orderId: number;
    value: string;
    isDisabled: boolean;
    onChange: (value: string) => void;
}) => {
    const { data, error, isLoading, reload } = useAsync(() => api.listOrderPromoSuggestions(orderId), [orderId]);
    const suggestions = data ?? [];
    const selectedKey = suggestions.some((promo) => promo.eligible && promo.code === value) ? value : null;
    const placeholder = isLoading ? "Loading promo codes…" : error ? "Promo codes unavailable" : "Choose a promo code";

    return (
        <>
            <Select
                label="Available promo codes"
                placeholder={data && data.length === 0 ? "No promo codes available" : placeholder}
                isDisabled={isDisabled || suggestions.length === 0}
                disabledKeys={suggestions.filter((promo) => !promo.eligible).map((promo) => promo.code)}
                selectedKey={selectedKey}
                onSelectionChange={(key) => {
                    if (key !== null) onChange(String(key));
                }}
            >
                {suggestions.map((promo) => (
                    <Select.Item key={promo.code} id={promo.code} value={{ id: promo.code, label: promo.code }} textValue={promo.code}>
                        <span className="block whitespace-normal [overflow-wrap:anywhere]">{promo.code}</span>
                        {promo.description && <span className="block text-sm font-normal whitespace-normal text-tertiary [overflow-wrap:anywhere]">{promo.description}</span>}
                        <span className="block text-sm font-normal whitespace-normal text-tertiary">{formatPromoConditions(promo)}</span>
                    </Select.Item>
                ))}
            </Select>
            {error && <ErrorBanner error={error} onRetry={reload} />}
            <Input label="Code" hint="Clear the code to remove the discount." value={value} onChange={onChange} isDisabled={isDisabled} />
        </>
    );
};
