import { useInfiniteQuery, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { REFETCH_ON_MOUNT } from "../../../lib/queryClient";
import { queryKeys } from "../../../lib/queryKeys";
import { getRuns, type RunFilter, getSchedules, runSchedule, setScheduleEnabled } from "../utils/Worker";

/** The task runs, a page at a time; reloaded every 15 seconds while shown. */
export function useRunsQuery(filter: RunFilter, enabled: boolean) {
    return useInfiniteQuery({
        queryKey: queryKeys.workerRuns(filter),
        queryFn: (obj) => getRuns(filter, obj.pageParam, obj.signal),
        enabled,
        retry: false,
        initialPageParam: undefined as number | undefined,
        getNextPageParam: (last) => last.next_before ?? undefined,
        refetchInterval: 15_000,
        ...REFETCH_ON_MOUNT,
    });
}

export function useSchedulesQuery(enabled: boolean) {
    return useQuery({
        queryKey: queryKeys.workerSchedules(),
        queryFn: (obj) => getSchedules(obj.signal),
        enabled,
        retry: false,
        ...REFETCH_ON_MOUNT,
    });
}

export function useSetEnabledMutation(id: number, onError: () => void) {
    const queryClient = useQueryClient();
    return useMutation({
        mutationFn: (enabled: boolean) => setScheduleEnabled(id, enabled),
        onSuccess: () => queryClient.invalidateQueries({ queryKey: queryKeys.workerSchedules() }),
        onError,
    });
}

export function useRunNowMutation(id: number, { onSuccess, onError }: { onSuccess: () => void; onError: () => void }) {
    const queryClient = useQueryClient();
    return useMutation({
        mutationFn: () => runSchedule(id),
        onSuccess: () => {
            queryClient.invalidateQueries({ queryKey: ["worker", "runs"] });
            onSuccess();
        },
        onError,
    });
}
