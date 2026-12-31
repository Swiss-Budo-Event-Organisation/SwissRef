import { getRequest } from "../../../lib/api";

export type CycleProduct = {
    id: string;
    name: string;
    description: string | null;
    price: string | null;
};

export function searchCycleProducts(term: string, signal: AbortSignal) {
    const url = `/api/shop/cycle-invoice/products/?search=${encodeURIComponent(term)}`;
    return getRequest<{ connected: boolean; results: CycleProduct[] }>(url, signal);
}
