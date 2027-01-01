import { getRequest } from "../../../lib/api";
import { ApplicationType, ExamType } from "../../../lib/types";
import type { AccountStateType } from "../../Accounts/utils/Accounts";

/** The referee profile in the user's full profile (profile.referee). */
export type RefereeProfileType = {
    id: number;
    address: number | null;
    dob: string | null;
    iban: string;
    phone: string;
    mobile: string;
    judomanager_id: number | null;
    share_email: boolean;
    share_phone: boolean;
    share_mobile: boolean;
    share_dob: boolean;
    share_address: boolean;
};

/**
 * The full profile of a user (api/user/<pk>/): the user's own, or for those
 * who may see it. Each user has a referee profile and an account.
 */
export type ProfileType = {
    id: number;
    first_name: string;
    last_name: string;
    username: string;
    email: string;
    referee: RefereeProfileType | null;
    /** Model permissions, such as "competition.add_event". */
    permissions: string[];
    is_staff: boolean;
    account: AccountStateType;
};

export async function getProfile(pk: number, signal: AbortSignal): Promise<ProfileType> {
    return getRequest(`/api/user/${pk}/`, signal);
}
/** A page of the user's own applications, the latest competition first. */
export type ApplicationPageType = {
    count: number;
    next: string | null;
    previous: string | null;
    results: ApplicationType[];
};

/**
 * The criteria of the historic search, all optional: the competition starts
 * between the dates (YYYY-MM-DD, both included), takes place at a location
 * matching `location`, has one of the statuses and contains `search`.
 */
export type HistoricSearchType = {
    start_after: string;
    start_before: string;
    location: string;
    status: number[];
    search: string;
};

export const NO_HISTORIC_SEARCH: HistoricSearchType = {
    start_after: "",
    start_before: "",
    location: "",
    status: [],
    search: "",
};

/** Whether no criterion is given. */
export function isEmptySearch(criteria: HistoricSearchType): boolean {
    return (
        !criteria.start_after &&
        !criteria.start_before &&
        !criteria.location.trim() &&
        criteria.status.length === 0 &&
        !criteria.search.trim()
    );
}

/** The query string of a page of applications matching the criteria, empty for the first page of all. */
export function applicationQuery(page: number, criteria?: HistoricSearchType): string {
    const params = new URLSearchParams();
    if (criteria) {
        if (criteria.start_after) params.append("start_after", criteria.start_after);
        if (criteria.start_before) params.append("start_before", criteria.start_before);
        if (criteria.location.trim()) params.append("location", criteria.location.trim());
        criteria.status.forEach((status) => params.append("status", String(status)));
        if (criteria.search.trim()) params.append("search", criteria.search.trim());
    }
    if (page > 1) params.append("page", String(page));
    const query = params.toString();
    return query ? `?${query}` : "";
}

export async function getApplications(
    page: number,
    signal: AbortSignal,
    criteria?: HistoricSearchType,
): Promise<ApplicationPageType> {
    return getRequest(`/api/applications/${applicationQuery(page, criteria)}`, signal);
}
export async function getExaminations(signal: AbortSignal): Promise<ExamType[]> {
    return getRequest("/api/examinations/user/", signal);
}

/** The invited referees with one role, such as all observers. */
export type InvitedGroupType = { role: string; label: string; referees: string[] };

/** A sent invitation as its invited referees read it. */
export type ReceivedInvitationType = {
    subject: string;
    message: string;
    sent: string;
    sender: string | null;
    /** Whether it replaces an invitation sent before. */
    is_update: boolean;
    event_name: string;
    location: string;
    address: string;
    start: string;
    end: string;
    info: string;
    /** The invited referees by role, in the order of the e-mail; each group by name. */
    groups: InvitedGroupType[];
    /** The reader's own role. */
    role: string;
    role_display: string;
};

/** The invitation sent last for one of the user's own applications. */
export async function getReceivedInvitation(application: number, signal: AbortSignal): Promise<ReceivedInvitationType> {
    return getRequest(`/api/applications/${application}/invitation/`, signal);
}
