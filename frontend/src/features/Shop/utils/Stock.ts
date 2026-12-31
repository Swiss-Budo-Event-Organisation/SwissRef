import api, { getRequest } from "../../../lib/api";
import { ItemState, localized } from "./Shop";

/** The stock of one size. */
export type StockRow = {
    id: number;
    item: number;
    name: string;
    name_de: string;
    name_fr: string;
    size: string;
    active: boolean;
    on_hand: number;
    /** Held for open orders. */
    reserved: number;
    /** Ordered and not in stock. */
    waiting: number;
    minimum: number;
    expected_on: string | null;
    /** The state of the item. */
    state: ItemState;
    category: number;
};

export type DeliveryData = {
    received_on: string;
    note: string;
    lines: ({ variant: number; quantity: number } | { order_line: number; quantity: number })[];
};

/** A booked line names its variant, and its order line if it was made to order. */
export type Delivery = Omit<DeliveryData, "lines"> & {
    id: number;
    lines: { variant: number; quantity: number; order_line?: number | null }[];
};

export type CorrectionData = {
    variant: number;
    quantity: number;
    reason: string;
    /** Also makes the item available or unavailable. */
    available?: boolean;
};

export type Correction = CorrectionData & { id: number; created: string };

export type StockSettings = Pick<StockRow, "minimum" | "expected_on">;

export async function saveStockBulk(variants: number[], settings: Partial<StockSettings>) {
    await api.post("/api/shop/stock/bulk/", { variants, ...settings });
}

/** The item and, if it has one, the size, e.g. "Shirt (M)". */
export function sizeName(row: StockRow): string {
    const name = localized(row, "name");
    return row.size ? `${name} (${row.size})` : name;
}

/** What is in stock and not ordered, less than nothing while orders wait. */
export function free(row: StockRow): number {
    return row.on_hand - row.reserved - row.waiting;
}

/** The sizes that can be ordered and have less free than their minimum, or orders waiting. */
export function toRestock(rows: StockRow[]): StockRow[] {
    return rows.filter((row) => row.active && free(row) < row.minimum);
}

export function getStock(signal: AbortSignal) {
    return getRequest<StockRow[]>("/api/shop/stock/", signal);
}

export function getDeliveries(signal: AbortSignal) {
    return getRequest<Delivery[]>("/api/shop/deliveries/", signal);
}

export function getCorrections(signal: AbortSignal) {
    return getRequest<Correction[]>("/api/shop/corrections/", signal);
}

export async function bookDelivery(data: DeliveryData) {
    await api.post("/api/shop/deliveries/", data);
}

export async function bookCorrection(data: CorrectionData) {
    await api.post("/api/shop/corrections/", data);
}

export async function saveStockSettings(id: number, data: StockSettings) {
    await api.patch(`/api/shop/stock/${id}/`, data);
}
