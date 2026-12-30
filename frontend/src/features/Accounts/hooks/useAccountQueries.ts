import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { REFETCH_ON_MOUNT } from "../../../lib/queryClient";
import { patchRemove } from "../../../lib/patch";
import { queryKeys } from "../../../lib/queryKeys";
import { invalidateNewUser } from "../../UserAdmin/hooks/useUserAdminQueries";
import {
    ApprovalData,
    approveAccount,
    deleteAccount,
    getGroups,
    getPendingAccounts,
    sendConfirmation,
} from "../utils/Accounts";

/** Callbacks of a mutation for the component, run after the cache is updated. */
type Callbacks = { onSuccess?: () => void; onError?: (error: unknown) => void };

export function usePendingAccountsQuery(enabled: boolean) {
    return useQuery({
        queryKey: queryKeys.pendingAccounts(),
        queryFn: (obj) => getPendingAccounts(obj.signal),
        enabled,
        ...REFETCH_ON_MOUNT,
    });
}

export function useGroupsQuery(enabled: boolean) {
    return useQuery({
        queryKey: queryKeys.groups(),
        queryFn: (obj) => getGroups(obj.signal),
        enabled,
        gcTime: REFETCH_ON_MOUNT.gcTime,
    });
}

/** Approves a registration; the user then counts as a new active user. */
export function useApproveAccountMutation(pk: number, { onSuccess, onError }: Callbacks = {}) {
    const queryClient = useQueryClient();
    return useMutation({
        mutationFn: (data: ApprovalData) => approveAccount(pk, data),
        onSuccess: () => {
            patchRemove<{ id: number }>(queryClient, queryKeys.pendingAccounts(), (account) => account.id === pk);
            queryClient.invalidateQueries({ queryKey: queryKeys.pendingAccounts() });
            invalidateNewUser(queryClient);
            onSuccess?.();
        },
        onError,
    });
}

/** Deletes a registration waiting for approval. */
export function useDeleteAccountMutation(pk: number, { onSuccess, onError }: Callbacks = {}) {
    const queryClient = useQueryClient();
    return useMutation({
        mutationFn: () => deleteAccount(pk),
        onSuccess: () => {
            patchRemove<{ id: number }>(queryClient, queryKeys.pendingAccounts(), (account) => account.id === pk);
            queryClient.invalidateQueries({ queryKey: queryKeys.pendingAccounts() });
            onSuccess?.();
        },
        onError,
    });
}

/** Sends the logged-in user a link to confirm their e-mail address. */
export function useSendConfirmationMutation(callbacks: {
    onSuccess?: (res: Awaited<ReturnType<typeof sendConfirmation>>) => void;
    onError?: (error: unknown) => void;
}) {
    return useMutation({ mutationFn: sendConfirmation, ...callbacks });
}
