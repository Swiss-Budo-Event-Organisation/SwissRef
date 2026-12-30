import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import api from "../../../lib/api";
import { ALWAYS_FRESH, REFETCH_ON_MOUNT } from "../../../lib/queryClient";
import { affected, outdate } from "../../../lib/affected";
import { patchRemove } from "../../../lib/patch";
import { queryKeys } from "../../../lib/queryKeys";
import {
    buildEventPayload,
    EditableEventType,
    getCategories,
    getEditableEvent,
    getEventApplications,
    getLocations,
    EventStatus,
} from "../utils/EventForm";
import { EventSearchType, searchEvents } from "../utils/EventSearch";

export function useLocationsQuery() {
    return useQuery({ queryKey: queryKeys.locations(), queryFn: (obj) => getLocations(obj.signal) });
}

export function useCategoriesQuery() {
    return useQuery({ queryKey: queryKeys.categories(), queryFn: (obj) => getCategories(obj.signal) });
}

export function useEditableEventQuery(pk: number) {
    // Always fresh: the form starts from what is saved now.
    return useQuery({
        queryKey: queryKeys.editableEvent(pk),
        queryFn: (obj) => getEditableEvent(pk, obj.signal),
        ...ALWAYS_FRESH,
    });
}

export function useEventApplicationsQuery(pk: number) {
    return useQuery({
        queryKey: queryKeys.eventApplications(pk),
        queryFn: (obj) => getEventApplications(pk, obj.signal),
        ...REFETCH_ON_MOUNT,
    });
}

export type EventPayload = ReturnType<typeof buildEventPayload>;

/**
 * Saves the event of the form with its competition days: creates it, or
 * with an id saves the changes. Resolves with the event as saved.
 */
export function useSaveEventMutation<Variables extends { payload: EventPayload }>(
    id: number | undefined,
    {
        onSuccess,
        onError,
    }: {
        onSuccess: (saved: EditableEventType, variables: Variables) => void;
        onError: (error: unknown) => void;
    },
) {
    const queryClient = useQueryClient();
    return useMutation({
        mutationFn: async ({ payload }: Variables): Promise<EditableEventType> =>
            (id !== undefined
                ? await api.put<EditableEventType>(`/api/events/${id}/edit/`, payload)
                : await api.post<EditableEventType>("/api/events/create/", payload)
            ).data,
        onSuccess: (saved, variables) => {
            // The form may have added a location.
            outdate(queryClient, [...affected.event(saved.id), queryKeys.locations()]);
            onSuccess(saved, variables);
        },
        onError,
    });
}

type Callbacks<Variables> = { onSuccess?: (variables: Variables) => void; onError?: (error: unknown) => void };

/** Adds an application for a referee to a competition of the event, for its admins. */
export function useAddApplicationMutation(event: number, competition: number, callbacks: Callbacks<number> = {}) {
    const queryClient = useQueryClient();
    return useMutation({
        mutationFn: (user: number) => api.post(`/api/events/${event}/applications/`, { user, competition }),
        onSuccess: (_data, user) => {
            outdate(queryClient, affected.event(event));
            callbacks.onSuccess?.(user);
        },
        onError: callbacks.onError,
    });
}

/** Sets the status of an application of the event, or deletes it with null. */
export function useChangeApplicationMutation(
    event: number,
    application: number,
    callbacks: Callbacks<number | null> = {},
) {
    const queryClient = useQueryClient();
    const url = `/api/events/${event}/applications/${application}/`;
    return useMutation({
        mutationFn: (status: number | null) => (status === null ? api.delete(url) : api.patch(url, { status })),
        onSuccess: (_data, status) => {
            if (status === null) {
                patchRemove<{ id: number }>(
                    queryClient,
                    queryKeys.eventApplications(event),
                    (a) => a.id === application,
                );
            }
            outdate(queryClient, affected.event(event));
            callbacks.onSuccess?.(status);
        },
        onError: callbacks.onError,
    });
}

/** What can be done to an event as a whole: each only sets its status, the data stays. */
export type EventAction = "archive" | "delete" | "reactivate";

/** Archives, deletes or reactivates (sets to active) an event. */
export function useEventActionMutation({
    onSuccess,
    onError,
}: {
    onSuccess: (variables: { event: number; action: EventAction }) => void;
    onError: (error: unknown) => void;
}) {
    const queryClient = useQueryClient();
    return useMutation({
        mutationFn: async ({ event, action }: { event: number; action: EventAction }) => {
            if (action === "delete") await api.delete(`/api/events/${event}/edit/`);
            else {
                const status = action === "archive" ? EventStatus.ARCHIVED : EventStatus.ACTIVE;
                await api.patch(`/api/events/${event}/status/`, { status });
            }
        },
        onSuccess: (_, variables) => {
            if (variables.action !== "reactivate") {
                patchRemove<{ id: number }>(queryClient, queryKeys.events(), (e) => e.id === variables.event);
            }
            outdate(queryClient, affected.event(variables.event));
            onSuccess(variables);
        },
        onError,
    });
}

/** The events matching the criteria; nothing is asked before the first search. */
export function useEventSearchQuery(criteria: EventSearchType | null) {
    return useQuery({
        queryKey: queryKeys.eventSearchResults(criteria),
        queryFn: (obj) => searchEvents(criteria!, obj.signal),
        enabled: criteria !== null,
        ...REFETCH_ON_MOUNT,
    });
}
