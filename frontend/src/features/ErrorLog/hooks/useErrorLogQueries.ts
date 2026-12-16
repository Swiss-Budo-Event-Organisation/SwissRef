import { useInfiniteQuery, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { REFETCH_ON_MOUNT } from "../../../lib/queryClient";
import { queryKeys } from "../../../lib/queryKeys";
import { type ErrorFilter, getError, getErrors, markErrorRead } from "../utils/ErrorLog";

/** The errors a page at a time, narrowed on the server by `filter`. */
export function useErrorsQuery(filter: ErrorFilter, enabled: boolean) {
    return useInfiniteQuery({
        queryKey: queryKeys.errorLog(filter),
        queryFn: (obj) => getErrors(filter, obj.pageParam, obj.signal),
        enabled,
        retry: false,
        initialPageParam: undefined as number | undefined,
        getNextPageParam: (last) => last.next_before ?? undefined,
        ...REFETCH_ON_MOUNT,
    });
}

export function useErrorQuery(pk: number) {
    return useQuery({
        queryKey: queryKeys.errorLogEntry(pk),
        queryFn: (obj) => getError(pk, obj.signal),
        ...REFETCH_ON_MOUNT,
    });
}

/** Marks an error as read; the list is loaded again, since the entry changed. */
export function useMarkReadMutation(pk: number) {
    const queryClient = useQueryClient();
    return useMutation({
        mutationFn: () => markErrorRead(pk),
        onSettled: () => {
            queryClient.invalidateQueries({ queryKey: queryKeys.errorLogEntry(pk) });
            queryClient.invalidateQueries({ queryKey: queryKeys.errorLogAll() });
        },
    });
}
