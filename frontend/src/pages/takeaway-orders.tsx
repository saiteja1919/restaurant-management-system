import { useState, type FormEvent } from "react";
import { SearchLg } from "@untitledui/icons";
import { useNavigate } from "react-router";
import { Button } from "@/components/base/buttons/button";
import { Form } from "@/components/base/form/form";
import { Input } from "@/components/base/input/input";
import { InlineError } from "@/components/feedback/error-banner";
import { ApiError, api } from "@/lib/api";

export const TakeawayOrderLookup = ({ restaurantId, isDisabled, isFinding, setIsFinding }: {
    restaurantId: number;
    isDisabled: boolean;
    isFinding: boolean;
    setIsFinding: (finding: boolean) => void;
}) => {
    const navigate = useNavigate();
    const [reference, setReference] = useState("");
    const [error, setError] = useState<string>();

    const findOrder = async (event: FormEvent<HTMLFormElement>) => {
        event.preventDefault();
        if (isDisabled || isFinding) return;
        const number = Number(reference);
        if (!/^\d+$/.test(reference.trim()) || !Number.isSafeInteger(number) || number < 1) {
            setError("Enter a valid invoice number.");
            return;
        }

        setError(undefined);
        setIsFinding(true);
        try {
            const order = await api.getOrderByInvoice(restaurantId, number);
            const locationPath = `/restaurants/${restaurantId}`;
            const orderPath = order.type === "dine_in"
                ? `/tables/${order.table_number}?order=${order.id}`
                : `/takeaway/${order.id}`;
            void navigate(locationPath + orderPath);
        } catch (err) {
            setError(err instanceof ApiError && err.status === 404 ? "No order found with that invoice number." : (err as Error).message);
        } finally {
            setIsFinding(false);
        }
    };

    return (
        <Form onSubmit={(event) => void findOrder(event)} className="flex flex-col gap-2">
            <div className="flex flex-wrap items-end gap-2">
                <Input size="sm" label="Invoice number" inputMode="numeric" value={reference} onChange={setReference} isDisabled={isFinding || isDisabled} />
                <Button type="submit" color="secondary" iconLeading={SearchLg} isLoading={isFinding} isDisabled={isDisabled}>
                    Find order
                </Button>
            </div>
            <InlineError message={error} />
        </Form>
    );
};
