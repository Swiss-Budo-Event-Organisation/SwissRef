import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ALWAYS_FRESH, REFETCH_ON_MOUNT } from "../../../lib/queryClient";
import { queryKeys } from "../../../lib/queryKeys";
import {
    AssignmentData,
    AssignmentPayload,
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

/** The competitions to offer on a day, or from today on without one. */
export function useAssignmentCompetitionsQuery(date: string | null) {
    return useQuery({
        queryKey: [...queryKeys.assignmentCompetitions(), date],
        queryFn: (obj) => getAssignmentCompetitions(date, obj.signal),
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
                queryClient.invalidateQueries({ queryKey: queryKeys.event(c.event) });
            });
            queryClient.invalidateQueries({ queryKey: queryKeys.assignmentCompetitions() });
        },
    });
}
