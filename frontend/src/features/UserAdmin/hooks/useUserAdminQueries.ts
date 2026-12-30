import { QueryClient, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ALWAYS_FRESH, REFETCH_ON_MOUNT } from "../../../lib/queryClient";
import { affected, outdate } from "../../../lib/affected";
import { patchRemove } from "../../../lib/patch";
import { queryKeys } from "../../../lib/queryKeys";
import {
    createUser,
    DeleteConfirmation,
    deleteUser,
    getCreateUserOptions,
    getManagedUser,
    getUserProfiles,
    ManagedUserData,
    NewUserData,
    removeSecondFactors,
    sendPasswordLink,
    setUserActive,
    updateManagedUser,
} from "../utils/Users";

/** Callbacks of a mutation for the component, run after the cache is updated. */
type Callbacks<Data> = { onSuccess?: (data: Data) => void; onError?: (error: unknown) => void };

/** All active users as other users see them. */
export function useUserProfilesQuery() {
    return useQuery({
        queryKey: queryKeys.profiles(),
        queryFn: (obj) => getUserProfiles(obj.signal),
        staleTime: 1000 * 60 * 5,
    });
}

/** The editable details of a user, loaded when the edit modal opens. */
export function useManagedUserQuery(pk: number, enabled: boolean) {
    return useQuery({
        queryKey: queryKeys.managedUser(pk),
        queryFn: (obj) => getManagedUser(pk, obj.signal),
        enabled,
        // Always the latest details when the modal opens.
        ...ALWAYS_FRESH,
    });
}

/** What the form to create users may offer. */
export function useCreateUserOptionsQuery(enabled: boolean) {
    return useQuery({
        queryKey: queryKeys.createUserOptions(),
        queryFn: (obj) => getCreateUserOptions(obj.signal),
        enabled,
        ...REFETCH_ON_MOUNT,
    });
}

/**
 * A new active user is listed with the profiles and, through the referee
 * profile the backend gives every user, with the referees to choose from.
 */
export function invalidateNewUser(queryClient: QueryClient) {
    outdate(queryClient, affected.newUser());
}

/** Creates a user, who is invited to set a password. */
export function useCreateUserMutation() {
    const queryClient = useQueryClient();
    return useMutation({
        mutationFn: async (data: NewUserData) => (await createUser(data)).data,
        onSuccess: () => invalidateNewUser(queryClient),
    });
}

export function useUpdateManagedUserMutation(pk: number, { onSuccess, onError }: Callbacks<unknown> = {}) {
    const queryClient = useQueryClient();
    return useMutation({
        mutationFn: (data: ManagedUserData) => updateManagedUser(pk, data),
        onSuccess: (data) => {
            outdate(queryClient, affected.user());
            onSuccess?.(data);
        },
        onError,
    });
}

export function useDeleteUserMutation(pk: number, { onSuccess }: Callbacks<unknown> = {}) {
    const queryClient = useQueryClient();
    return useMutation({
        mutationFn: (data: DeleteConfirmation) => deleteUser(pk, data),
        onSuccess: (data) => {
            patchRemove<{ id: number }>(queryClient, queryKeys.profiles(), (user) => user.id === pk);
            patchRemove<{ user?: number }>(queryClient, queryKeys.referees(), (referee) => referee.user === pk);
            outdate(queryClient, affected.user());
            onSuccess?.(data);
        },
    });
}

/** Deactivates or reactivates a user; only active users are offered as referees. */
export function useSetActiveMutation(pk: number, { onSuccess, onError }: Callbacks<{ is_active: boolean }> = {}) {
    const queryClient = useQueryClient();
    return useMutation({
        mutationFn: (active: boolean) => setUserActive(pk, active),
        onSuccess: (data) => {
            // Only active users are offered as referees.
            if (!data.is_active) {
                patchRemove<{ user?: number }>(queryClient, queryKeys.referees(), (referee) => referee.user === pk);
            }
            outdate(queryClient, affected.user());
            onSuccess?.(data);
        },
        onError,
    });
}

export function useRemoveSecondFactorsMutation(pk: number, { onSuccess }: Callbacks<{ detail: string }> = {}) {
    const queryClient = useQueryClient();
    return useMutation({
        mutationFn: () => removeSecondFactors(pk),
        onSuccess: (data) => {
            queryClient.invalidateQueries({ queryKey: queryKeys.managedUser(pk) });
            onSuccess?.(data);
        },
    });
}

export function useSendPasswordLinkMutation(pk: number, callbacks: Callbacks<{ detail: string }> = {}) {
    return useMutation({ mutationFn: () => sendPasswordLink(pk), ...callbacks });
}
