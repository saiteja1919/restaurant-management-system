import type { OrderLine } from "./api";

export interface OrderItemSummary {
    key: string;
    menuItemId: number;
    portion: string;
    unitPrice: string;
    quantity: number;
    entries: OrderLine[];
}

export function summarizeOrderItems(items: readonly OrderLine[]): OrderItemSummary[] {
    const groups = new Map<string, OrderItemSummary>();

    for (const item of items) {
        const key = JSON.stringify([item.menu_item_id, item.portion, item.unit_price]);
        const group = groups.get(key);
        if (group) {
            group.quantity += item.quantity;
            group.entries.push(item);
        } else {
            groups.set(key, {
                key,
                menuItemId: item.menu_item_id,
                portion: item.portion,
                unitPrice: item.unit_price,
                quantity: item.quantity,
                entries: [item],
            });
        }
    }

    return [...groups.values()];
}
