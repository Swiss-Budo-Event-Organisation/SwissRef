import api, { getRequest } from "../../../lib/api";
import { localized } from "./Shop";

export type OrderStatus = "placed" | "in_progress" | "completed" | "cancelled";

/** Some pieces of one size, with the name and price as ordered. */
export type OrderLine = {
    id: number;
    name: string;
    name_de: string;
    name_fr: string;
    size: string;
    price: string;
    personalisation: string;
    quantity: number;
    cancelled: number;
    handed_over: number;
    /** The pieces at hand, not yet handed over. */
    reserved: number;
};

export type Order = {
    id: number;
    status: OrderStatus;
    remark: string;
    /** Why the shop cancelled, if it did. */
    cancel_reason: string;
    /** Where it is collected; not available once that stopped being a collection event. */
    event: { id: number; name: string; start: string; available: boolean } | null;
    created: string;
    /** Of what is not cancelled. */
    total: string;
    lines: OrderLine[];
};

export type NewOrder = {
    key: string;
    remark: string;
    event: number | null;
    lines: { variant: number; quantity: number; price: string; personalisation: string }[];
};

export type Pieces = { id: number; quantity: number }[];

export function getOrders(page: number, signal: AbortSignal) {
    return getRequest<{ next: string | null; results: Order[] }>(`/api/shop/orders/?page=${page}`, signal);
}

export async function placeOrder(data: NewOrder) {
    await api.post("/api/shop/orders/", data);
}

/** Cancels the pieces, or without any the whole order. */
export async function cancelOrder(id: number, lines?: Pieces) {
    await api.post(`/api/shop/orders/${id}/cancel/`, lines ? { lines } : {});
}

/** The pieces of a line still to hand over. */
export function outstanding(line: OrderLine): number {
    return line.quantity - line.cancelled - line.handed_over;
}

/** The colour of the badge of each status. */
export const STATUS_COLOURS: Record<OrderStatus, string> = {
    placed: "primary",
    in_progress: "info",
    completed: "success",
    cancelled: "secondary",
};

/** The name and, if it has one, the size, e.g. "Shirt (M)". */
export function lineName(line: OrderLine): string {
    const name = localized(line, "name");
    return line.size ? `${name} (${line.size})` : name;
}

/** Changes where one's own order is collected, or with `byShop` anyone's. */
export async function setOrderEvent(id: number, event: number | null, byShop = false) {
    await api.post(`/api/shop/${byShop ? "manage/" : ""}orders/${id}/event/`, { event });
}
