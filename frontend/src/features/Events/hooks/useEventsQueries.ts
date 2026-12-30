import { useInfiniteQuery, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { affected, outdate } from "../../../lib/affected";
import { patchOwnApplication, patchOwnRequest } from "../../../lib/patch";
import { queryKeys } from "../../../lib/queryKeys";
import { SHORT_LIVED } from "../../../lib/queryClient";
import { AccommodationRequestInput } from "../../../lib/types";
import { createOwnRequest, getBookingRequests, updateOwnRequest } from "../utils/Accommodation";
import { applyForCompetition, cancelOwnApplication } from "../utils/Competition";
import { getEvent, getEvents } from "../utils/Events";
import { getExpenseLog, getExpenseSheet, getOwnExpenses } from "../utils/Expenses";
import { getPastEvents, NO_FILTER, PastEventsFilterType, PastEventsTab } from "../utils/PastEvents";

/** Callbacks of a mutation for the component, run after the cache is updated. */
type Callbacks = { onSuccess?: () => void; onError?: (error: unknown) => void; onSettled?: () => void };

/**
 * The past events of a tab matching the search and filter, loaded a page
 * at a time, the latest first. Nothing is loaded unless enabled.
 */
export function usePastEventsQuery(
    tab: PastEventsTab,
    search: string = "",
    filter: PastEventsFilterType = NO_FILTER,
    enabled: boolean = true,
) {
    return useInfiniteQuery({
        queryKey: queryKeys.pastEventsPage(tab, search.trim(), filter),
        queryFn: (obj) => getPastEvents(obj.pageParam, obj.signal, tab, search, filter),
        enabled,
        // Invalid criteria and missing permissions are not retried.
        retry: false,
        initialPageParam: 1,
        getNextPageParam: (last, pages) => (last.next ? pages.length + 1 : undefined),
        ...SHORT_LIVED,
    });
}

export function useEventsQuery() {
    return useQuery({
        queryKey: queryKeys.events(),
        queryFn: (obj) => getEvents(obj.signal),
        gcTime: 1000 * 60 * 60,
    });
}

export function useEventQuery(pk: number) {
    return useQuery({
        queryKey: queryKeys.event(pk),
        queryFn: (obj) => getEvent(pk, obj.signal),
        gcTime: 1000 * 60 * 60,
    });
}

/** Applies the logged-in user for a competition of the event. */
export function useApplyMutation(competition: number, event: number, { onSuccess, onError }: Callbacks = {}) {
    const queryClient = useQueryClient();
    return useMutation({
        mutationFn: (request?: AccommodationRequestInput) => applyForCompetition(competition, request),
        onSuccess: (response) => {
            patchOwnApplication(queryClient, response.data);
            outdate(queryClient, affected.event(event));
            onSuccess?.();
        },
        onError,
    });
}

/** Changes the logged-in user's accommodation request for the event. */
export function useUpdateRequestMutation(event: number, { onSuccess, onError }: Callbacks = {}) {
    const queryClient = useQueryClient();
    return useMutation({
        mutationFn: ({ id, input }: { id: number; input: AccommodationRequestInput }) => updateOwnRequest(id, input),
        onSuccess: (request) => {
            patchOwnRequest(queryClient, request);
            outdate(queryClient, affected.event(event));
            onSuccess?.();
        },
        onError,
    });
}

/** Makes the referee's missing request for the event, e.g. after their application was selected again. */
export function useCreateRequestMutation(event: number, { onSuccess, onError }: Callbacks = {}) {
    const queryClient = useQueryClient();
    return useMutation({
        mutationFn: (input: AccommodationRequestInput) => createOwnRequest(event, input),
        onSuccess: (request) => {
            patchOwnRequest(queryClient, request);
            outdate(queryClient, affected.event(event));
            onSuccess?.();
        },
        onError,
    });
}

/** The booking list of an event, for its admins and invitors. */
export function useBookingRequestsQuery(event: number, enabled: boolean = true) {
    return useQuery({
        queryKey: queryKeys.eventAccommodation(event),
        queryFn: (obj) => getBookingRequests(event, obj.signal),
        enabled,
        retry: false,
    });
}

/** Withdraws one of the logged-in user's applications. */
export function useWithdrawMutation(application: number, { onSuccess, onError, onSettled }: Callbacks = {}) {
    const queryClient = useQueryClient();
    return useMutation({
        mutationFn: () => cancelOwnApplication(application),
        onSuccess: (response) => {
            patchOwnApplication(queryClient, response.data);
            outdate(queryClient, affected.anyEvent());
            onSuccess?.();
        },
        onError,
        onSettled,
    });
}

/** The expenses of all referees of an event, for those who manage them. */
export function useExpenseSheetQuery(event: number) {
    return useQuery({
        queryKey: queryKeys.eventExpenses(event),
        queryFn: (obj) => getExpenseSheet(event, obj.signal),
        retry: false,
    });
}

/** The log of the expense entries of an event, once asked for. */
export function useExpenseLogQuery(event: number, enabled: boolean) {
    return useQuery({
        queryKey: queryKeys.eventExpenseLog(event),
        queryFn: (obj) => getExpenseLog(event, obj.signal),
        enabled,
        retry: false,
    });
}

/** The requesting referee's own expenses of an event, once asked to confirm them. */
export function useOwnExpensesQuery(event: number) {
    return useQuery({
        queryKey: queryKeys.ownExpenses(event),
        queryFn: (obj) => getOwnExpenses(event, obj.signal),
        retry: false,
    });
}
