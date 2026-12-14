import api, { getRequest } from "../../../lib/api";
import { HeldLicense } from "../../Invitations/utils/Invitation";

/** A competition as a column of the grid, or as an offer of the picker. */
/** What the picker lists: the details of a competition and when its invitation went out. */
export type AssignmentChoice = {
    id: number;
    event: number;
    event_name: string;
    location: string;
    categories: string[];
    start: string;
    end: string;
    /** Number of referees needed, if known. */
    needed: number | null;
    invitor: number;
    /** When the invitation sent last went out; null while none was sent. */
    sent: string | null;
};

/** A competition of the grid, with the counts of its referees. */
export type AssignmentCompetition = AssignmentChoice & {
    /** Applications that were not cancelled. */
    applied: number;
    /** Referees picked now: in the draft, the invitation sent last or selected. */
    picked: number;
    /** Whether changes after sending wait in a draft. */
    has_draft: boolean;
};

/** The most competitions the grid shows at once. */
export const MAX_GRID_COMPETITIONS = 10;

/** An appointment of a referee in a competition outside the grid. */
export type OutsideAppointment = {
    competition: number;
    event: number;
    event_name: string;
    start: string;
    end: string;
    status: number;
    status_display: string;
};

/** A referee's row: their applications by competition id, and what is picked and invited. */
export type AssignmentRow = {
    referee: number;
    name: string;
    license: HeldLicense | null;
    /** Postal code and city, if the referee has an address. */
    place: string | null;
    applications: Record<string, { id: number; status: number; status_display: string }>;
    picked: number[];
    /** The competitions whose invitation sent last invites the referee. */
    invited: number[];
    outside_appointments: OutsideAppointment[];
};

export type AssignmentData = {
    competitions: AssignmentCompetition[];
    referees: AssignmentRow[];
};

export type AssignmentGroup = { id: number; name: string; count: number };

export type AssignmentOptions = { can_assign: boolean; groups: AssignmentGroup[] };

/** The picks to save: the referees picked for each competition, by competition id. */
export type AssignmentPayload = { competitions: Record<number, number[]> };

export async function getAssignmentOptions(signal: AbortSignal): Promise<AssignmentOptions> {
    return getRequest("/api/competition/assignment/options/", signal);
}

/** The days to list competitions for (YYYY-MM-DD, both included); empty for the next 30 days. */
export type AssignmentRange = { start: string; end: string };

/** The competitions the user may invite for from the start to the end day, by default of the next 30 days. */
export async function getAssignmentCompetitions(
    range: AssignmentRange,
    signal: AbortSignal,
): Promise<AssignmentChoice[]> {
    const params = new URLSearchParams();
    if (range.start) params.set("start", range.start);
    if (range.end) params.set("end", range.end);
    const query = params.size ? `?${params}` : "";
    return getRequest(`/api/competition/assignment/competitions/${query}`, signal);
}

export async function getAssignment(
    competitions: number[],
    referees: number[],
    groups: number[],
    signal: AbortSignal,
): Promise<AssignmentData> {
    const params = new URLSearchParams({ competitions: competitions.join(",") });
    if (referees.length) params.set("referees", referees.join(","));
    if (groups.length) params.set("groups", groups.join(","));
    return getRequest(`/api/competition/assignment/?${params}`, signal);
}

export async function saveAssignment(payload: AssignmentPayload): Promise<AssignmentData> {
    return (await api.put<AssignmentData>("/api/competition/assignment/", payload)).data;
}

/** Application.Status in the backend. */
export const STATUS = {
    NOSHOW: -4,
    DECLINED: -3,
    CANCELLED: -2,
    NOTSELECTED: -1,
    APPLIED: 0,
    SELECTED: 1,
    INVITED: 2,
    PARTICIPATED: 3,
} as const;

/** Applications that can no longer be picked or unpicked here. */
export function isFixed(status: number | undefined): boolean {
    return status === STATUS.NOSHOW || status === STATUS.CANCELLED || status === STATUS.PARTICIPATED;
}

/** Whether two competitions overlap in time; one that starts when the other ends doesn't. */
export function overlaps(
    a: Pick<AssignmentCompetition, "start" | "end">,
    b: Pick<AssignmentCompetition, "start" | "end">,
): boolean {
    return new Date(a.start) < new Date(b.end) && new Date(b.start) < new Date(a.end);
}

/** Changes the invitor made to the picks, by "referee:competition"; true picks, false unpicks. */
export type Changes = ReadonlyMap<string, boolean>;

export const cellKey = (referee: number, competition: number) => `${referee}:${competition}`;

export function isPicked(row: AssignmentRow, competition: number, changes: Changes): boolean {
    return changes.get(cellKey(row.referee, competition)) ?? row.picked.includes(competition);
}

/** The new changes after the cell was toggled; a change that restores the saved pick is dropped. */
export function toggled(row: AssignmentRow, competition: number, changes: Changes): Changes {
    const next = new Map(changes);
    const key = cellKey(row.referee, competition);
    const now = !isPicked(row, competition, changes);
    if (now === row.picked.includes(competition)) next.delete(key);
    else next.set(key, now);
    return next;
}

/** The competitions of the grid the referee is picked for. */
export function pickedFor(row: AssignmentRow, competitions: AssignmentCompetition[], changes: Changes) {
    return competitions.filter((c) => isPicked(row, c.id, changes));
}

/** Why a row warns: it is picked for several competitions, or one that overlaps an appointment outside the grid. */
export type RowWarning = {
    /** The competitions of the grid the referee is picked for. */
    picked: AssignmentCompetition[];
    /** Appointments outside the grid that overlap a picked competition. */
    outside: OutsideAppointment[];
    /** Pairs of picked competitions whose times overlap. */
    overlapping: [AssignmentCompetition, AssignmentCompetition][];
};

/** The row's warning, or null when it is picked for no or exactly one competition. */
export function rowWarning(
    row: AssignmentRow,
    competitions: AssignmentCompetition[],
    changes: Changes,
): RowWarning | null {
    const picked = pickedFor(row, competitions, changes);
    const outside = row.outside_appointments.filter((a) => picked.some((c) => overlaps(c, a)));
    if (picked.length + outside.length < 2) return null;
    const overlapping: RowWarning["overlapping"] = [];
    picked.forEach((a, i) => picked.slice(i + 1).forEach((b) => overlaps(a, b) && overlapping.push([a, b])));
    return { picked, outside, overlapping };
}

/** "full" when enough referees are picked, "over" when more than needed, "open" while some are missing. */
export function fill(competition: AssignmentCompetition, picked: number): "open" | "full" | "over" | "unknown" {
    if (competition.needed === null) return "unknown";
    if (picked > competition.needed) return "over";
    return picked === competition.needed ? "full" : "open";
}

/** The number of referees picked for each competition, with the changes. */
export function pickCounts(rows: AssignmentRow[], competitions: AssignmentCompetition[], changes: Changes) {
    return new Map(competitions.map((c) => [c.id, rows.filter((r) => isPicked(r, c.id, changes)).length] as const));
}

/** The picks to save: all referees picked for each competition, also those in hidden rows. */
export function payload(
    rows: AssignmentRow[],
    competitions: AssignmentCompetition[],
    changes: Changes,
): AssignmentPayload {
    return {
        competitions: Object.fromEntries(
            competitions.map((c) => [c.id, rows.filter((r) => isPicked(r, c.id, changes)).map((r) => r.referee)]),
        ),
    };
}

/** The competitions of the same day on one page of the picker are listed by date. */
export function dayOf(start: string): string {
    const d = new Date(start);
    const pad = (n: number) => String(n).padStart(2, "0");
    return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
}

/** Parses "1,2,3" from the address; anything else is dropped. */
export function parseIds(value: string | null): number[] {
    return [
        ...new Set(
            (value ?? "")
                .split(",")
                .map(Number)
                .filter((n) => Number.isInteger(n) && n > 0),
        ),
    ];
}

/** The items by key, in the order the keys first appear. */
export function groupBy<T, K>(items: T[], key: (item: T) => K): Map<K, T[]> {
    const groups = new Map<K, T[]>();
    items.forEach((item) => {
        const k = key(item);
        groups.set(k, [...(groups.get(k) ?? []), item]);
    });
    return groups;
}

/** The state of a competition's invitation: not started, a draft, or sent (with changes waiting in a draft or not). */
export function invitationState(c: AssignmentCompetition): "sent" | "changed" | "draft" | "none" {
    if (c.sent) return c.has_draft ? "changed" : "sent";
    return c.has_draft ? "draft" : "none";
}
