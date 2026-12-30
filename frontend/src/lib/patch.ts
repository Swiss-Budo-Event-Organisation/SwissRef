/**
 * Puts what a save changed into the loaded data, so it shows at once, before
 * the data is loaded again (see affected). Only called once the server has
 * accepted the save, so a failed save leaves nothing wrong on screen. What the
 * server works out itself, such as texts and permissions, is left to loading
 * again.
 */
import { QueryClient, QueryKey } from "@tanstack/react-query";
import { queryKeys } from "./queryKeys";
import { AccommodationRequestType, CompetitionType, EventType, OwnApplicationSummary } from "./types";

/** Changes the loaded data under exactly this key; nothing happens if there is none. */
function patch<T>(queryClient: QueryClient, queryKey: QueryKey, change: (data: T) => T): void {
    queryClient.setQueryData<T>(queryKey, (data) => (data === undefined ? data : change(data)));
}

/** Changes the event in the list of upcoming events and on its own page. */
function patchEvent(queryClient: QueryClient, change: (data: EventType) => EventType): void {
    patch<EventType[]>(queryClient, queryKeys.events(), (events) => events.map(change));
    // Only the events themselves, not the lists under their keys.
    queryClient.setQueriesData<EventType>(
        { queryKey: queryKeys.allEvents(), predicate: (query) => query.queryKey.length === 2 },
        (data) => (data === undefined ? data : change(data)),
    );
}

/** The user applied for a competition, or withdrew. */
export function patchOwnApplication(
    queryClient: QueryClient,
    application: OwnApplicationSummary & { competition: number },
): void {
    const { id, status, can_cancel } = application;
    const own = (competition: CompetitionType) =>
        competition.id === application.competition
            ? { ...competition, own_application: { id, status, can_cancel } }
            : competition;
    patchEvent(queryClient, (data) => ({ ...data, competitions: data.competitions?.map(own) }));
}

/** The user's accommodation request for an event was made or changed. */
export function patchOwnRequest(queryClient: QueryClient, request: AccommodationRequestType): void {
    patchEvent(queryClient, (data) =>
        data.id === request.event ? { ...data, own_accommodation_request: request } : data,
    );
}

/** Takes an entry out of a loaded list, e.g. one that was deleted. */
export function patchRemove<T>(queryClient: QueryClient, queryKey: QueryKey, removed: (entry: T) => boolean): void {
    patch<T[]>(queryClient, queryKey, (entries) => entries.filter((entry) => !removed(entry)));
}
