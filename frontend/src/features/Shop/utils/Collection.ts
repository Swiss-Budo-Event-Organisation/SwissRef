import api, { getRequest } from "../../../lib/api";
import { downloadFile } from "../../../lib/download";
import { formatDate } from "../../../lib/helper";

/** An event at which orders can be collected. */
export type CollectionEvent = { id: number; name: string; start: string; order_until: string | null };

export type CollectionPoint = { order_until: string | null };

/** The events that can be chosen, or with `all` every marked one. */
export function getCollectionEvents(all: boolean, signal: AbortSignal) {
    return getRequest<CollectionEvent[]>(`/api/shop/collection-events/${all ? "?all=1" : ""}`, signal);
}

export function getCollectionPoint(event: number, signal: AbortSignal) {
    return getRequest<{ point: CollectionPoint | null }>(`/api/shop/events/${event}/collection/`, signal);
}

/** Marks the event, or with null unmarks it. */
export async function saveCollectionPoint(event: number, point: CollectionPoint | null) {
    if (point) await api.put(`/api/shop/events/${event}/collection/`, point);
    else await api.delete(`/api/shop/events/${event}/collection/`);
}

export async function downloadPackingList(event: number, format: "pdf" | "xlsx") {
    await downloadFile(`/api/shop/events/${event}/packing-list/`, `packing-list.${format}`, { as: format });
}

/** The name and day of an event, e.g. "Cup Bern, 12 Jan 2027". */
export function eventLabel(event: { name: string; start: string }): string {
    return `${event.name}, ${formatDate(event.start)}`;
}
