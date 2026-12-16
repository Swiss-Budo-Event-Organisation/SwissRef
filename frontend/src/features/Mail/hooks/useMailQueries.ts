import { useMutation, useQuery } from "@tanstack/react-query";
import { queryKeys } from "../../../lib/queryKeys";
import { REFETCH_ON_MOUNT } from "../../../lib/queryClient";
import { getMailOptions, getMailUsers, sendMail } from "../utils/Mail";

/** Whether the user may send e-mails, and the groups to add; undefined while unknown. */
export function useMailOptionsQuery() {
    return useQuery({
        queryKey: queryKeys.mailOptions(),
        queryFn: (obj) => getMailOptions(obj.signal),
        retry: false,
        ...REFETCH_ON_MOUNT,
    });
}

/** Every user an e-mail may go to, to pick them by name. */
export function useMailUsersQuery(enabled: boolean) {
    return useQuery({
        queryKey: queryKeys.mailUsers(),
        queryFn: (obj) => getMailUsers({}, obj.signal),
        enabled,
        retry: false,
        ...REFETCH_ON_MOUNT,
    });
}

/** Sends the e-mail; nothing is saved, so no query is refreshed. */
export function useSendMail() {
    return useMutation({ mutationFn: sendMail });
}
