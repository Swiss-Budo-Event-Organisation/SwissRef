import api, { getRequest } from "../../../lib/api";

/** What the e-mail form may offer (api/mail/options/). */
export type MailOptions = {
    can_send: boolean;
    /** The user groups to add, with the number of users they would add. */
    groups: { id: number; name: string; count: number }[];
};

/** A user an e-mail may go to, with the current (highest) license. */
export type MailUser = { id: number; name: string; license: { id: number; name: string } | null };

/** The user groups and licenses that narrow down the users; empty means any. */
export type MailUserFilter = { groups?: number[]; licenses?: number[] };

/** The most recipients (users and further addresses) of one e-mail, as the server allows. */
export const MAX_RECIPIENTS = 500;

export type MailPayload = { subject: string; body: string; users: number[]; emails: string[] };

export async function getMailOptions(signal: AbortSignal): Promise<MailOptions> {
    return getRequest("/api/mail/options/", signal);
}

/** The users an e-mail may go to, by name. */
export async function getMailUsers(
    filter: MailUserFilter,
    signal: AbortSignal = new AbortController().signal,
): Promise<MailUser[]> {
    const params = new URLSearchParams();
    if (filter.groups?.length) params.set("groups", filter.groups.join(","));
    if (filter.licenses?.length) params.set("licenses", filter.licenses.join(","));
    const query = params.size > 0 ? `?${params}` : "";
    return getRequest(`/api/mail/users/${query}`, signal);
}

/** Queues the e-mail; resolves to the number of recipients. */
export async function sendMail(payload: MailPayload): Promise<number> {
    return (await api.post<{ recipients: number }>("/api/mail/", payload)).data.recipients;
}

/** The ids of those added to the recipients, without those already among them. */
export function addUsers(current: number[], added: number[]): number[] {
    const known = new Set(current);
    return [...current, ...added.filter((id) => !known.has(id))];
}
