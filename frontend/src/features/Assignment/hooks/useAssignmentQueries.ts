import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ALWAYS_FRESH, REFETCH_ON_MOUNT } from "../../../lib/queryClient";
import { affected, outdate } from "../../../lib/affected";
import { queryKeys } from "../../../lib/queryKeys";
import {
    AssignmentData,
    AssignmentPayload,
    AssignmentRange,
    getAssignment,
    getAssignmentCompetitions,
    getAssignmentOptions,
    saveAssignment,
} from "../utils/Assignment";

/** Whether the user may assign, and the groups to add; undefined while unknown. */
export function useAssignmentOptionsQuery() {
    return useQuery({
        queryKey: queryKeys.assignmentOptions(),
        queryFn: (obj) => getAssignmentOptions(obj.signal),
        retry: false,
        ...REFETCH_ON_MOUNT,
    });
}

/** The competitions to offer between two days, by default those of the next 30 days. */
export function useAssignmentCompetitionsQuery(range: AssignmentRange) {
    return useQuery({
        queryKey: [...queryKeys.assignmentCompetitions(), range.start, range.end],
        queryFn: (obj) => getAssignmentCompetitions(range, obj.signal),
        // Keeps the list, and the date fields with it, on screen while the new days load.
        placeholderData: keepPreviousData,
        ...ALWAYS_FRESH,
    });
}

/** The grid of the competitions, with rows for the added referees and the members of the added groups. */
export function useAssignmentQuery(competitions: number[], referees: number[], groups: number[]) {
    return useQuery({
        queryKey: queryKeys.assignment(competitions, referees, groups),
        queryFn: (obj) => getAssignment(competitions, referees, groups, obj.signal),
        // Rows added meanwhile keep the picks the invitor made.
        placeholderData: (previous) => previous,
        ...ALWAYS_FRESH,
    });
}

/** Save the picks; the invitation pages and the event pages show them afterwards. */
export function useSaveAssignmentMutation() {
    const queryClient = useQueryClient();
    return useMutation({
        mutationFn: (payload: AssignmentPayload) => saveAssignment(payload),
        onSuccess: (data: AssignmentData) => {
            data.competitions.forEach((c) => {
                queryClient.invalidateQueries({ queryKey: queryKeys.invitation(c.id) });
                outdate(queryClient, affected.event(c.event));
            });
            queryClient.invalidateQueries({ queryKey: queryKeys.assignmentCompetitions() });
        },
    });
}
