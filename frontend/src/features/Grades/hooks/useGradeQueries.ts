import { useInfiniteQuery, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import api from "../../../lib/api";
import { ALWAYS_FRESH, REFETCH_ON_MOUNT } from "../../../lib/queryClient";
import { AttendancePayload, GradesPayload } from "../utils/Attendance";
import {
    attendanceUrl,
    AttendanceOverviewType,
    getAttendance,
    getEventGrades,
    getOwnGrades,
    GradeType,
} from "../utils/Grades";
import { listOwnFeedback } from "../../Feedback/utils/Feedback";
import { affected, outdate } from "../../../lib/affected";
import { queryKeys } from "../../../lib/queryKeys";
import { getGrade, getGradeOptions, getGradePage, GradeFilter } from "../utils/GradeList";

/** All grades matching the filter, a page at a time, the latest first. */
export function useGradePagesQuery(filter: GradeFilter, enabled = true) {
    return useInfiniteQuery({
        enabled,
        queryKey: queryKeys.gradePage(filter),
        queryFn: (obj) => getGradePage(obj.pageParam, filter, obj.signal),
        // Invalid criteria are not retried.
        retry: false,
        initialPageParam: 1,
        getNextPageParam: (last, pages) => (last.next ? pages.length + 1 : undefined),
        ...REFETCH_ON_MOUNT,
    });
}

/** Whether the user may list all grades; undefined while unknown. */
export function useGradeOptionsQuery() {
    return useQuery({
        queryKey: queryKeys.gradeOptions(),
        queryFn: (obj) => getGradeOptions(obj.signal),
        retry: false,
        ...REFETCH_ON_MOUNT,
    });
}

export function useGradeQuery(pk: number) {
    return useQuery({
        queryKey: queryKeys.grade(pk),
        queryFn: (obj) => getGrade(pk, obj.signal),
        retry: false,
        ...REFETCH_ON_MOUNT,
    });
}

export function useAttendanceQuery(competition: number) {
    // Always fresh: the form starts from what is saved now.
    return useQuery({
        queryKey: queryKeys.attendance(competition),
        queryFn: (obj) => getAttendance(competition, obj.signal),
        ...ALWAYS_FRESH,
    });
}

export function useEventGradesQuery(event: number, enabled = true) {
    return useQuery({
        queryKey: queryKeys.eventGrades(event),
        queryFn: (obj) => getEventGrades(event, obj.signal),
        ...REFETCH_ON_MOUNT,
        enabled,
    });
}

export function useOwnGradesQuery(enabled = true) {
    return useQuery({
        queryKey: queryKeys.ownGrades(),
        queryFn: (obj) => getOwnGrades(obj.signal),
        ...REFETCH_ON_MOUNT,
        enabled,
    });
}

/** The contest feedback about the user, shown with their grades. */
export function useOwnFeedbackQuery() {
    return useQuery({
        queryKey: queryKeys.ownFeedback(),
        queryFn: (obj) => listOwnFeedback(obj.signal),
        // Entries arrive from phones at any time.
        staleTime: 0,
    });
}

function useSaveMutation<Payload>(
    competition: number,
    event: number,
    send: (payload: Payload) => Promise<{ data: AttendanceOverviewType }>,
    // Whether the save may record results of exams.
    examines = false,
) {
    const queryClient = useQueryClient();
    return useMutation({
        mutationFn: async (payload: Payload) => {
            const response = await send(payload);
            return response.data;
        },
        onSuccess: (result) => {
            queryClient.setQueryData(queryKeys.attendance(competition), result);
            outdate(queryClient, [
                ...affected.event(event),
                queryKeys.grades(),
                ...(examines ? affected.examination() : []),
            ]);
        },
    });
}

/** Step 1: who attended, and referees added as attended. */
export function useSaveAttendanceMutation(competition: number, event: number) {
    return useSaveMutation<AttendancePayload>(competition, event, (payload) =>
        api.put<AttendanceOverviewType>(attendanceUrl(competition), payload),
    );
}

/** Step 2: the grades, notes and exam results, sent to the grades endpoint. */
export function useSaveGradesMutation(competition: number, event: number) {
    return useSaveMutation<GradesPayload>(
        competition,
        event,
        (payload) => api.post<AttendanceOverviewType>("/api/grades/", { competition, ...payload }),
        true,
    );
}

/**
 * Change the parts of a grade the user may change, such as a note. The
 * graded referee changes their personal note through their own endpoint,
 * the others through the admin endpoint.
 */
export function useUpdateGradeMutation() {
    const queryClient = useQueryClient();
    return useMutation({
        mutationFn: async ({ id, data }: { id: number; data: Partial<GradeType> }) => {
            const own = Object.keys(data).every((field) => field === "personal_note");
            const response = await api.patch<GradeType>(own ? `/api/grades/user/${id}/` : `/api/grades/${id}/`, data);
            return response.data;
        },
        onSuccess: (grade) => {
            queryClient.invalidateQueries({ queryKey: queryKeys.eventGrades(grade.event) });
            queryClient.invalidateQueries({ queryKey: queryKeys.grades() });
        },
    });
}

/** Delete a grade; it is only marked deleted and can be restored. */
export function useDeleteGradeMutation(grade: GradeType) {
    const queryClient = useQueryClient();
    return useMutation({
        mutationFn: async () => {
            await api.delete(`/api/grades/${grade.id}/`);
        },
        onSuccess: () => {
            if (grade.event != null) queryClient.invalidateQueries({ queryKey: queryKeys.eventGrades(grade.event) });
            queryClient.invalidateQueries({ queryKey: queryKeys.grades() });
        },
    });
}
