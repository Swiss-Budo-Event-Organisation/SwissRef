import api, { getRequest } from "../../../lib/api";
import { downloadFile } from "../../../lib/download";
import { Order, Pieces } from "./Orders";

export type ManagedOrder = Order & { user_name: string };

export type OrderFilter = "open" | "completed" | "cancelled";

/** A line waiting for goods to be made for it. */
export type MadeToOrderLine = {
    id: number;
    order: number;
    name: string;
    name_de: string;
    name_fr: string;
    size: string;
    personalisation: string;
    waiting: number;
};

export type OrderAction =
    | { id: number; action: "start" }
    | { id: number; action: "handover"; lines?: Pieces }
    | { id: number; action: "cancel"; reason: string; lines?: Pieces };

export function getManagedOrders(filter: OrderFilter, event: string, signal: AbortSignal) {
    const params = new URLSearchParams({ status: filter, ...(event ? { event } : {}) });
    return getRequest<ManagedOrder[]>(`/api/shop/manage/orders/?${params}`, signal);
}

export async function actOnOrder({ id, action, ...data }: OrderAction) {
    await api.post(`/api/shop/manage/orders/${id}/${action}/`, data);
}

export function getMadeToOrder(signal: AbortSignal) {
    return getRequest<MadeToOrderLine[]>("/api/shop/made-to-order/", signal);
}

export async function downloadMadeToOrder() {
    await downloadFile("/api/shop/made-to-order/csv/", "made-to-order.csv");
}
