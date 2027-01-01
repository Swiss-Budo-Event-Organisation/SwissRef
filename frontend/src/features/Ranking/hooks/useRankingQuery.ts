import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { REFETCH_ON_MOUNT } from "../../../lib/queryClient";
import { queryKeys } from "../../../lib/queryKeys";
import { getRanking, RankingFilter } from "../utils/Ranking";

/** The ranking for the filter, with the grade of each event if `details`. */
export function useRankingQuery(filter: RankingFilter, details: boolean) {
    return useQuery({
        queryKey: queryKeys.ranking(filter, details),
        queryFn: (obj) => getRanking(filter, details, obj.signal),
        // The table stays while another filter loads, unless it lacks the columns asked for.
        placeholderData: (previous, query) => (query?.queryKey[3] === details ? keepPreviousData(previous) : undefined),
        ...REFETCH_ON_MOUNT,
    });
}
