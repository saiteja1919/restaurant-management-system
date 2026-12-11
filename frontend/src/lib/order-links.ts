import type { Order } from "@/lib/api";

export const orderEditorPath = (order: Pick<Order, "id" | "restaurant_id" | "type" | "table_number">) => {
    const location = `/restaurants/${order.restaurant_id}`;
    return order.type === "dine_in"
        ? `${location}/tables/${order.table_number}?order=${order.id}`
        : `${location}/takeaway/${order.id}`;
};
