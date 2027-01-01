import i18n from "../../../i18n";
import api, { getRequest } from "../../../lib/api";
import { errorCode, httpStatus, responseData } from "../../../lib/errors";

/** The highest license of a referee; the lower the level, the higher the license. */
export type HeldLicense = { name: string; level: number };

/** An application as shown on the invitation page. */
export type InvitationApplicationType = {
    id: number;
    user: number;
    name: string;
    status: number;
    status_display: string;
    created: string;
    has_email: boolean;
    /** False for cancelled applications and those of a past competition. */
    selectable: boolean;
    /** Deactivated and deleted referees are not offered for new invitations, but stay where they are invited. */
    account: "active" | "inactive" | "deleted";
    /** The referee's accommodation request for the event, if they made one. */
    accommodation_request?: {
        id: number;
        accommodation: number | null;
        accommodation_name: string | null;
        arrival: string | null;
        departure: string | null;
        remark: string;
    } | null;
};

/** InvitedReferee.Role in the backend. */
export type Role = "referee" | "head_referee" | "observer" | "candidate" | "exam_candidate" | "sport_commissioner";

export type RoleOption = { value: Role; label: string };

/** An invited referee and their role. */
export type InvitedRefereeData = {
    referee: number;
    role: Role;
    /** Number of the travel group (carpool) of the referee, if they are in one. */
    travel_group?: number | null;
};

/** The most travel groups an invitation can have (MAX_TRAVEL_GROUPS in the backend). */
export const MAX_TRAVEL_GROUPS = 20;

export type InvitationDataType = {
    /** Null until a draft is saved. */
    id: number | null;
    subject: string;
    message: string;
    referees: InvitedRefereeData[];
    /** Users who get a copy of the e-mail. */
    copy_users: number[];
    /** Further e-mail addresses that get a copy. */
    copy_emails: string[];
    /** The number of travel groups the referees can be put into. */
    travel_groups?: number;
    created: string | null;
    modified: string | null;
    sent: string | null;
    /** False when it was marked as sent without sending the e-mail. */
    emailed: boolean;
};

/** The e-mail of an invitation, for sending it yourself. */
export type InvitationEmailType = {
    subject: string;
    body: string;
    /** The addresses of the invited referees and the further recipients. */
    recipients: string[];
    /** Invited referees without an e-mail address. */
    missing_email: string[];
};

export type InvitationOverviewType = {
    competition: {
        id: number;
        event: number;
        event_name: string;
        location: string;
        start: string;
        end: string;
        info: string;
        invitor: number;
        /** Number of referees needed. */
        referees: number | null;
        /** Whether the event offers accommodation. */
        has_accommodation?: boolean;
        /** The license asked for, and the least license accepted, if any. */
        desired_level?: string;
        minimum_level?: string | null;
    };
    /** The highest license of each referee, by referee id; referees without a license are missing. */
    licenses?: Record<number, HeldLicense>;
    /** Postal code and city of each referee with an address, by referee id. */
    places?: Record<number, string>;
    /** The roles an invited referee can have, with their labels. */
    roles: RoleOption[];
    invitation: InvitationDataType;
    last_sent: InvitationDataType | null;
    applications: InvitationApplicationType[];
    /** The referees in an observer group of one of the competition's categories: only they can be observers. */
    observers: number[];
    /** Only after sending: invited referees without an e-mail address. */
    missing_email?: string[];
    /** Only after marking it as sent: the e-mail to send yourself. */
    email?: InvitationEmailType;
};

/** The invitation as a viewer of the category reads it. */
export type ReadOnlyInvitationType = {
    read_only: true;
    competition: Pick<
        InvitationOverviewType["competition"],
        "id" | "event" | "event_name" | "location" | "start" | "end"
    >;
    /** Being prepared and not sent yet. */
    draft: ReadOnlyInvitationTextType | null;
    last_sent: ReadOnlyInvitationTextType | null;
};

export type ReadOnlyInvitationTextType = {
    subject: string;
    message: string;
    sent: string | null;
    modified: string;
    groups: { role: string; label: string; referees: string[] }[];
};

export type InvitationForm = {
    /** The invited referees in the order they were selected. */
    referees: InvitedRefereeData[];
    subject: string;
    message: string;
    copyUsers: number[];
    copyEmails: string[];
    /** The number of travel groups, G1 to Gn. */
    travelGroups: number;
};

export function invitationForm(data: InvitationOverviewType): InvitationForm {
    const { invitation } = data;
    return {
        referees: invitation.referees.map((r) => ({ ...r })),
        subject: invitation.subject,
        message: invitation.message,
        copyUsers: invitation.copy_users ?? [],
        copyEmails: invitation.copy_emails ?? [],
        travelGroups: invitation.travel_groups ?? 0,
    };
}

/** A plausible e-mail address; the server checks it properly. */
export function isEmail(value: string): boolean {
    return /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(value.trim());
}

/**
 * Add an e-mail address to the further recipients. Returns an error message
 * instead when the address is not valid or already added.
 */
export function addCopyEmail(form: InvitationForm, value: string): InvitationForm | string {
    const result = addEmailTo(form.copyEmails, value);
    return typeof result === "string" ? result : { ...form, copyEmails: result };
}

/**
 * The addresses with the given one added, or an error message when it is
 * not valid or already in the list.
 */
export function addEmailTo(emails: string[], value: string): string[] | string {
    const email = value.trim();
    if (!isEmail(email)) return i18n.t("invitations:copy.invalid");
    if (emails.some((e) => e.toLowerCase() === email.toLowerCase())) return i18n.t("invitations:copy.duplicate");
    return [...emails, email];
}

export type InvitationPayload = {
    referees: InvitedRefereeData[];
    subject: string;
    message: string;
    copy_users: number[];
    copy_emails: string[];
    travel_groups: number;
    /** Save or send even though invited referees have an overlapping appointment. */
    acknowledge_conflicts?: boolean;
};

/** The request body; each referee is invited once. */
export function invitationPayload(form: InvitationForm): InvitationPayload {
    const byReferee = new Map<number, InvitedRefereeData>();
    form.referees.forEach((entry) => {
        if (!byReferee.has(entry.referee)) byReferee.set(entry.referee, entry);
    });
    return {
        referees: [...byReferee.values()].map(({ referee, role, travel_group }) =>
            // Groups that were removed or never set up are left out.
            travel_group && travel_group <= form.travelGroups ? { referee, role, travel_group } : { referee, role },
        ),
        subject: form.subject.trim(),
        message: form.message,
        copy_users: [...new Set(form.copyUsers)],
        copy_emails: form.copyEmails,
        travel_groups: form.travelGroups,
    };
}

/**
 * What a payload says, independent of the order in which referees and
 * recipients were chosen: equal snapshots mean nothing changed.
 */
export function payloadSnapshot(payload: InvitationPayload): string {
    return JSON.stringify({
        ...payload,
        // Acknowledging the conflicts changes nothing in the invitation; undefined is left out.
        acknowledge_conflicts: undefined,
        referees: [...payload.referees].sort((a, b) => a.referee - b.referee),
        copy_users: [...payload.copy_users].sort((a, b) => a - b),
        copy_emails: [...payload.copy_emails].sort(),
    });
}

export function isInvited(form: InvitationForm, referee: number): boolean {
    return form.referees.some((r) => r.referee === referee);
}

/** The role of an invited referee, or null if they are not invited. */
export function roleOf(form: InvitationForm, referee: number): Role | null {
    return form.referees.find((r) => r.referee === referee)?.role ?? null;
}

/** The head referee, or null if none is chosen yet. */
export function headReferee(form: InvitationForm): number | null {
    return form.referees.find((r) => r.role === "head_referee")?.referee ?? null;
}

/** The travel group of an invited referee, or null. */
export function travelGroupOf(form: InvitationForm, referee: number): number | null {
    return form.referees.find((r) => r.referee === referee)?.travel_group ?? null;
}

/** Put an invited referee into a travel group, or into none with null. */
export function setTravelGroup(form: InvitationForm, referee: number, group: number | null): InvitationForm {
    return {
        ...form,
        referees: form.referees.map((r) => (r.referee === referee ? { ...r, travel_group: group } : r)),
    };
}

/** Set the number of travel groups; referees in a group that no longer exists get none. */
export function setTravelGroups(form: InvitationForm, count: number): InvitationForm {
    const travelGroups = Math.min(Math.max(Math.trunc(count) || 0, 0), MAX_TRAVEL_GROUPS);
    return {
        ...form,
        travelGroups,
        referees: form.referees.map((r) =>
            r.travel_group && r.travel_group > travelGroups ? { ...r, travel_group: null } : r,
        ),
    };
}

/** Select a referee, as a referee, or deselect them. */
export function toggleReferee(form: InvitationForm, referee: number): InvitationForm {
    if (isInvited(form, referee)) {
        return { ...form, referees: form.referees.filter((r) => r.referee !== referee) };
    }
    return { ...form, referees: [...form.referees, { referee, role: "referee" }] };
}

/**
 * Give an invited referee a role; they are invited if they are not yet.
 * There is only one head referee, so the previous one becomes a referee.
 */
export function setRole(form: InvitationForm, referee: number, role: Role): InvitationForm {
    const referees = form.referees.map((r): InvitedRefereeData => {
        if (r.referee === referee) return { ...r, referee, role };
        if (role === "head_referee" && r.role === "head_referee") return { ...r, role: "referee" };
        return r;
    });
    if (!isInvited(form, referee)) referees.push({ referee, role });
    return { ...form, referees };
}

/**
 * The roles a referee can be given. Only members of an observer group of one
 * of the competition's categories can be observers; a referee who is one
 * already keeps the option, so the role shows until it is changed.
 */
export function rolesFor(roles: RoleOption[], observers: ReadonlySet<number>, referee: number, role: Role | null) {
    if (observers.has(referee) || role === "observer") return roles;
    return roles.filter((r) => r.value !== "observer");
}

/** The groups of the invited referees, in the order of the e-mail. */
export const ROLE_GROUPS: { role: Role; label: string }[] = [
    {
        role: "head_referee",
        get label() {
            return i18n.t("invitations:groups.head_referee");
        },
    },
    {
        role: "observer",
        get label() {
            return i18n.t("invitations:groups.observer");
        },
    },
    {
        role: "referee",
        get label() {
            return i18n.t("invitations:groups.referee");
        },
    },
    {
        role: "exam_candidate",
        get label() {
            return i18n.t("invitations:groups.exam_candidate");
        },
    },
    {
        role: "sport_commissioner",
        get label() {
            return i18n.t("invitations:groups.sport_commissioner");
        },
    },
    {
        role: "candidate",
        get label() {
            return i18n.t("invitations:groups.candidate");
        },
    },
];

export type InvitedGroup = { role: Role; label: string; referees: { id: number; name: string }[] };

/** The invited referees grouped by role, each group by name; empty groups are left out. */
export function invitedGroups(form: InvitationForm, names: Map<number, string>): InvitedGroup[] {
    const invited = invitationPayload(form).referees;
    return ROLE_GROUPS.map(({ role, label }) => ({
        role,
        label,
        referees: invited
            .filter((r) => r.role === role)
            .map((r) => ({ id: r.referee, name: names.get(r.referee) ?? i18n.t("invitations:unknownReferee") }))
            .sort((a, b) => a.name.localeCompare(b.name)),
    })).filter((group) => group.referees.length > 0);
}

export function invitationUrl(competition: number) {
    return `/api/competition/${competition}/invitation/`;
}

export async function getInvitation(
    competition: number,
    signal: AbortSignal,
): Promise<InvitationOverviewType | ReadOnlyInvitationType> {
    return getRequest(invitationUrl(competition), signal);
}

/** Another competition a referee is selected for, invited to or took part in. */
export type AppointmentType = {
    competition: number;
    event: number;
    event_name: string;
    start: string;
    end: string;
    status: number;
    status_display: string;
};

/** An invited referee with appointments that overlap the competition. */
export type InvitationConflictType = {
    referee: number;
    name: string;
    appointments: AppointmentType[];
};

/**
 * The overlapping appointments the server refused the invitation for, or
 * null if it was refused for another reason. Sending the request again with
 * acknowledge_conflicts goes ahead.
 */
export function invitationConflicts(error: unknown): InvitationConflictType[] | null {
    if (httpStatus(error) !== 409 || errorCode(error) !== "invitation_conflicts") return null;
    const conflicts = (responseData(error) as { conflicts?: unknown }).conflicts;
    return Array.isArray(conflicts) ? (conflicts as InvitationConflictType[]) : null;
}

/** The invited referees of the form with an overlapping appointment; nothing is saved. */
export async function getInvitationConflicts(
    competition: number,
    payload: InvitationPayload,
): Promise<InvitationConflictType[]> {
    const { data } = await api.post<{ conflicts: InvitationConflictType[] }>(
        `${invitationUrl(competition)}conflicts/`,
        payload,
    );
    return Array.isArray(data?.conflicts) ? data.conflicts : [];
}
