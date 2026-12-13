import { useInfiniteQuery } from "@tanstack/react-query";
import { REFETCH_ON_MOUNT } from "../../../lib/queryClient";
import { queryKeys } from "../../../lib/queryKeys";
import { type AuditFilter, getAuditLog } from "../utils/AuditLog";

/**
 * The log of an object, a page at a time, the newest first. Nothing is
 * loaded unless enabled, and the log is loaded again whenever it is opened.
 */
export function useAuditLogQuery(target: string, filter: AuditFilter, enabled: boolean) {
    return useInfiniteQuery({
        queryKey: queryKeys.auditLog(target, filter),
        queryFn: (obj) => getAuditLog(target, filter, obj.pageParam, obj.signal),
        enabled,
        // Invalid criteria and missing permissions are not retried.
        retry: false,
        initialPageParam: undefined as number | undefined,
        getNextPageParam: (last) => last.next_before ?? undefined,
        ...REFETCH_ON_MOUNT,
    });
}
