import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import api from "../../../lib/api";
import { ALWAYS_FRESH } from "../../../lib/queryClient";
import { affected, outdate } from "../../../lib/affected";
import { queryKeys } from "../../../lib/queryKeys";
import {
    getInvitation,
    InvitationEmailType,
    invitationUrl,
    InvitationOverviewType,
    InvitationPayload,
} from "../utils/Invitation";

export function useInvitationQuery(competition: number) {
    // Always fresh: the form starts from what is saved now.
    return useQuery({
        queryKey: queryKeys.invitation(competition),
        queryFn: (obj) => getInvitation(competition, obj.signal),
        ...ALWAYS_FRESH,
    });
}

/** The e-mail of the given form, to send it yourself; nothing is saved. */
export function useInvitationEmailMutation(competition: number) {
    return useMutation({
        mutationFn: async (payload: InvitationPayload) =>
            (await api.post<InvitationEmailType>(`${invitationUrl(competition)}email/`, payload)).data,
    });
}

type Callbacks<Variables> = {
    onSuccess: (result: InvitationOverviewType, variables: Variables) => void;
    onError: (error: unknown, variables: Variables) => void;
};

/**
 * The page shows what the server sent back; the event's competitions show
 * whether the invitation is sent.
 */
function useSaved(competition: number, event: number) {
    const queryClient = useQueryClient();
    return (result: InvitationOverviewType) => {
        queryClient.setQueryData(queryKeys.invitation(competition), result);
        outdate(queryClient, affected.event(event));
    };
}

export type SaveInvitation = { send: boolean; payload: InvitationPayload };

/**
 * Save the invitation as a draft, or with send also send it. The callbacks
 * are options of the mutation, so they run even when the form is replaced
 * by the new data.
 */
export function useSaveInvitationMutation(
    competition: number,
    event: number,
    { onSuccess, onError }: Callbacks<SaveInvitation>,
) {
    const saved = useSaved(competition, event);
    const url = invitationUrl(competition);
    return useMutation({
        mutationFn: async ({ send, payload }: SaveInvitation) =>
            (send
                ? await api.post<InvitationOverviewType>(`${url}send/`, payload)
                : await api.put<InvitationOverviewType>(url, payload)
            ).data,
        onSuccess: (result, variables) => {
            saved(result);
            onSuccess(result, variables);
        },
        onError,
    });
}

/**
 * Mark the invitation as sent without sending the e-mail. The callbacks are
 * options of the mutation, so they run even when the form is replaced by the
 * new data.
 */
export function useMarkSentMutation(
    competition: number,
    event: number,
    { onSuccess, onError }: Callbacks<InvitationPayload>,
) {
    const saved = useSaved(competition, event);
    return useMutation({
        mutationFn: async (payload: InvitationPayload) =>
            (await api.post<InvitationOverviewType>(`${invitationUrl(competition)}mark-sent/`, payload)).data,
        onSuccess: (result, variables) => {
            saved(result);
            onSuccess(result, variables);
        },
        onError,
    });
}
