import { useQuery } from "@tanstack/react-query";
import { queryKeys } from "../lib/queryKeys";
import { getAddress, getLicenses, getReferees, searchReferees } from "../lib/requests";

/** Every referee, to pick them in a form. */
export function useRefereesQuery(enabled: boolean = true) {
    return useQuery({
        queryKey: queryKeys.referees(),
        queryFn: (obj) => getReferees(obj.signal),
        enabled,
    });
}

/** The referees (only the examiners if `examiners`) found by the search, none while it is empty. */
export function useRefereeSearchQuery(search: string, examiners: boolean = false) {
    return useQuery({
        queryKey: queryKeys.refereeSearch(search, examiners),
        queryFn: (obj) => searchReferees(search, examiners, obj.signal),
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
