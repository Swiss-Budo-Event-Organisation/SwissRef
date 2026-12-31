import api, { getRequest } from "../../../lib/api";
import { localized } from "./Shop";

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
    minimum: number;
    expected_on: string | null;
};

export type DeliveryData = {
    received_on: string;
    note: string;
    lines: { variant: number; quantity: number }[];
};

export type Delivery = DeliveryData & { id: number };

export type CorrectionData = { variant: number; quantity: number; reason: string };

export type Correction = CorrectionData & { id: number; created: string };

export type StockSettings = Pick<StockRow, "minimum" | "expected_on">;

/** The item and, if it has one, the size, e.g. "Shirt (M)". */
export function sizeName(row: StockRow): string {
    const name = localized(row, "name");
    return row.size ? `${name} (${row.size})` : name;
}

/** The sizes that can be ordered and have less than their minimum. */
export function toRestock(rows: StockRow[]): StockRow[] {
    return rows.filter((row) => row.active && row.on_hand < row.minimum);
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
