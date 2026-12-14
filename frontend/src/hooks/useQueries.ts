import { useQuery } from "@tanstack/react-query";
import { queryKeys } from "../lib/queryKeys";
import { getAddress, getLicenses, getReferees, searchExaminers } from "../lib/requests";

/** Every referee, to pick them in a form. */
export function useRefereesQuery(enabled: boolean = true) {
    return useQuery({
        queryKey: queryKeys.referees(),
        queryFn: (obj) => getReferees(obj.signal),
        enabled,
    });
}

/** The examiners found by the search, none while it is empty. */
export function useExaminerSearchQuery(search: string) {
    return useQuery({
        queryKey: queryKeys.examinerSearch(search),
        queryFn: (obj) => searchExaminers(search, obj.signal),
        enabled: search !== "",
    });
}

export function useLicenseQuery() {
    return useQuery({
        queryKey: queryKeys.licenses(),
        queryFn: (obj) => getLicenses(obj.signal),
    });
}

export function useAddressQuery(pk: number, enabled: boolean = true) {
    return useQuery({
        queryKey: queryKeys.address(pk),
        queryFn: (obj) => getAddress(pk, obj.signal),
        enabled: enabled,
    });
}
