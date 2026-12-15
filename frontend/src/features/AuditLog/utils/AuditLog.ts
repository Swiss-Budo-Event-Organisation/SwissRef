import { api } from "../../../lib/api";

/** One changed field of an entry: the old and new value, or what a many-to-many field gained or lost. */
export type AuditChange = {
    field: string;
    label: string;
    old?: unknown;
    new?: unknown;
    added?: string[];
    removed?: string[];
};

export type AuditEntry = {
    id: number;
    created: string;
    action: string;
    action_display: string;
    target: { type: string; label: string; id: string; repr: string };
    related: { type: string; id: string } | null;
    actor: { id: number | null; repr: string } | null;
    source: string;
    source_display: string;
    task: string;
    batch_id: string;
    changes: AuditChange[];
};

export type AuditPage = { results: AuditEntry[]; next_before: number | null };

/** What narrows the log; an empty text means any. */
export type AuditFilter = {
    action: string;
    source: string;
    /** The kind of object, e.g. "competition.event". */
    type: string;
    /** First and last day (YYYY-MM-DD). */
    since: string;
    until: string;
};

export const NO_FILTER: AuditFilter = { action: "", source: "", type: "", since: "", until: "" };

/** The actions and sources the log knows, by the code the server uses. */
export const ACTIONS = ["created", "updated", "archived", "restored", "deleted", "anonymised"] as const;
export const SOURCES = ["api", "admin", "task", "system"] as const;

/** How many entries a page has; the server's default. */
export const PAGE_SIZE = 20;

/** The entries of the object `target` ("app.model:id", e.g. "competition.event:3") and its children, newest first. */
export async function getAuditLog(
    target: string,
    filter: AuditFilter,
    before: number | undefined,
    signal: AbortSignal,
): Promise<AuditPage> {
    const params: Record<string, string> = { target, limit: String(PAGE_SIZE) };
    if (filter.action) params.action = filter.action;
    if (filter.source) params.source = filter.source;
    if (filter.type) params.type = filter.type;
    if (filter.since) params.since = filter.since;
    // The whole last day counts.
    if (filter.until) params.until = `${filter.until}T23:59:59`;
    if (before !== undefined) params.before = String(before);
    return (await api.get<AuditPage>("/api/log/", { params, signal })).data;
}

/**
 * The entries of one request, task or script run together, in the order
 * they come: consecutive entries with the same batch.
 */
export function groupByBatch(entries: AuditEntry[]): AuditEntry[][] {
    const groups: AuditEntry[][] = [];
    for (const entry of entries) {
        const last = groups[groups.length - 1];
        if (last && last[0].batch_id === entry.batch_id) last.push(entry);
        else groups.push([entry]);
    }
    return groups;
}

/** A logged value as text; nothing is shown as an empty string. */
export function formatValue(value: unknown): string {
    if (value === null || value === undefined || value === "") return "";
    if (typeof value === "string") return value;
    if (Array.isArray(value)) return value.map(formatValue).join(", ");
    if (typeof value === "object") return JSON.stringify(value);
    return String(value);
}

/** The kinds of object a log can hold, by the code the server uses ("app.model"). */
export type AuditType =
    | "auth.user"
    | "referee.referee"
    | "accounts.account"
    | "competition.grade"
    | "referee.examination"
    | "helper.address"
    | "competition.event"
    | "competition.competition"
    | "competition.accommodation"
    | "competition.accommodationrequest"
    | "competition.invitation"
    | "competition.invitedreferee"
    | "competition.application"
    | "competition.expense"
    | "competition.expenseday"
    | "competition.expensesettings";

/** What the log of a user, an event and a competition can hold, to filter by. */
export const USER_LOG_TYPES: readonly AuditType[] = [
    "auth.user",
    "referee.referee",
    "accounts.account",
    "competition.grade",
    "referee.examination",
    "helper.address",
];
export const EXAMINATION_LOG_TYPES: readonly AuditType[] = ["referee.examination"];
export const EVENT_LOG_TYPES: readonly AuditType[] = [
    "competition.event",
    "competition.competition",
    "competition.accommodation",
    "competition.accommodationrequest",
    "competition.expense",
    "competition.expenseday",
    "competition.expensesettings",
];
export const COMPETITION_LOG_TYPES: readonly AuditType[] = [
    "competition.competition",
    "competition.invitation",
    "competition.invitedreferee",
    "competition.application",
];
