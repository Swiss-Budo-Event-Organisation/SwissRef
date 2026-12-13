import { useInfiniteQuery, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { REFETCH_ON_MOUNT } from "../../../lib/queryClient";
import { queryKeys } from "../../../lib/queryKeys";
import {
    createExamination,
    ExaminationFilter,
    getExamination,
    getExaminationOptions,
    getExaminationPage,
    NewExamination,
    updateExamination,
} from "../utils/Examinations";

/** What the user may do with examinations; the same for a while. */
export function useExaminationOptionsQuery() {
    return useQuery({
        queryKey: queryKeys.examinationOptions(),
        queryFn: (obj) => getExaminationOptions(obj.signal),
    });
}

/** The examinations matching the filter, a page at a time, the latest first. */
export function useExaminationsQuery(filter: ExaminationFilter, enabled: boolean) {
    return useInfiniteQuery({
        queryKey: queryKeys.examinationPage(filter),
        queryFn: (obj) => getExaminationPage(obj.pageParam, filter, obj.signal),
        enabled,
        // Invalid criteria and missing permissions are not retried.
        retry: false,
        initialPageParam: 1,
        getNextPageParam: (last, pages) => (last.next ? pages.length + 1 : undefined),
        ...REFETCH_ON_MOUNT,
    });
}

export function useExaminationQuery(pk: number, enabled: boolean) {
    return useQuery({
        queryKey: queryKeys.examination(pk),
        queryFn: (obj) => getExamination(pk, obj.signal),
        enabled,
        retry: false,
        ...REFETCH_ON_MOUNT,
    });
}

/** Records an examination; the lists are loaded again, and so are the referees' licenses. */
export function useCreateExaminationMutation() {
    const queryClient = useQueryClient();
    return useMutation({
        mutationFn: (data: NewExamination) => createExamination(data),
        onSuccess: () => {
            queryClient.invalidateQueries({ queryKey: queryKeys.examinations() });
            queryClient.invalidateQueries({ queryKey: queryKeys.profiles() });
        },
    });
}

/** Changes an examination; its page and the lists are loaded again. */
export function useUpdateExaminationMutation(pk: number) {
    const queryClient = useQueryClient();
    return useMutation({
        mutationFn: (data: Partial<Omit<NewExamination, "candidate">>) => updateExamination(pk, data),
        onSuccess: () => {
            queryClient.invalidateQueries({ queryKey: queryKeys.examinations() });
            queryClient.invalidateQueries({ queryKey: queryKeys.profiles() });
        },
    });
}
