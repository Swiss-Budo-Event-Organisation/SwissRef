import api, { getRequest } from "../../../lib/api";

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
    /** The pieces at hand. */
    reserved: number;
};

export type Order = {
    id: number;
    status: OrderStatus;
    remark: string;
    created: string;
    /** Of what is not cancelled. */
    total: string;
    lines: OrderLine[];
};

export type NewOrder = {
    key: string;
    remark: string;
    lines: { variant: number; quantity: number; price: string; personalisation: string }[];
};

export type Pieces = { id: number; quantity: number }[];

export function getOrders(signal: AbortSignal) {
    return getRequest<Order[]>("/api/shop/orders/", signal);
}

export async function placeOrder(data: NewOrder) {
    await api.post("/api/shop/orders/", data);
}

/** Cancels the pieces, or without any the whole order. */
export async function cancelOrder(id: number, lines?: Pieces) {
    await api.post(`/api/shop/orders/${id}/cancel/`, lines ? { lines } : {});
}
