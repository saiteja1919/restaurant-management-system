import type { TableLayout } from "@/lib/api";

export const tableNumbers = (layout: TableLayout | undefined) =>
    layout?.ranges.flatMap(([first, last]) => Array.from({ length: last - first + 1 }, (_, index) => first + index)) ?? [];

export const tableLabel = (number: number, layout?: TableLayout) => layout?.names[number] ?? `Table ${number}`;

export const tableOptionLabel = (number: number, layout?: TableLayout) =>
    layout?.names[number] ? `${layout.names[number]} (Table ${number})` : tableLabel(number);
