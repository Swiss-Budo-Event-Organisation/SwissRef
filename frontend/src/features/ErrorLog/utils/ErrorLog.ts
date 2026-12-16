import { api } from "../../../lib/api";

export type ErrorPerson = { id: number | null; repr: string };

/** An error as the list shows it: without payload and stack. */
export type ErrorEntry = {
    id: number;
    occurred_at: string;
    method: string;
    endpoint: string;
    error_type: string;
    summary: string;
    user: ErrorPerson | null;
    read_at: string | null;
    read_by: ErrorPerson | null;
};

/** An error in full; only the detail page loads these. */
export type ErrorDetail = ErrorEntry & {
    message: string;
    payload: unknown;
    error_stack: string;
};

export type ErrorPage = { results: ErrorEntry[]; next_before: number | null };

export type ReadStatus = "" | "read" | "unread";

/** What narrows the errors; an empty text means any. */
export type ErrorFilter = {
    /** Part of the endpoint, the type or message of the error or the user. */
    search: string;
    status: ReadStatus;
    /** First and last day (YYYY-MM-DD), in the user's time zone. */
    since: string;
    until: string;
};

export const NO_ERROR_FILTER: ErrorFilter = { search: "", status: "", since: "", until: "" };

/** The errors per request; the server's default. */
export const PAGE_SIZE = 20;

/** Fewer errors than this on show start a request for more in the background. */
export const MIN_SHOWN = 3;

export function isFiltered(filter: ErrorFilter): boolean {
    return filter.search.trim() !== "" || filter.status !== "" || filter.since !== "" || filter.until !== "";
}

/** The start of the first day, as the user's time zone has it. */
function startOfDay(day: string): Date {
    return new Date(`${day}T00:00:00`);
}

/** The end of the last day, as the user's time zone has it. */
function endOfDay(day: string): Date {
    return new Date(`${day}T23:59:59.999`);
}

/** Whether a loaded error passes the filter; the same rules as the server's. */
export function matches(error: ErrorEntry, filter: ErrorFilter): boolean {
    const search = filter.search.trim().toLowerCase();
    if (search) {
        const haystack = [error.endpoint, error.error_type, error.summary, error.user?.repr ?? ""];
        if (!haystack.some((text) => text.toLowerCase().includes(search))) return false;
    }
    if (filter.status === "read" && !error.read_at) return false;
    if (filter.status === "unread" && error.read_at) return false;
    const time = new Date(error.occurred_at).getTime();
    if (filter.since && time < startOfDay(filter.since).getTime()) return false;
    if (filter.until && time > endOfDay(filter.until).getTime()) return false;
    return true;
}

/** The errors of several pages, each once, the newest first. */
export function mergeErrors(...lists: ErrorEntry[][]): ErrorEntry[] {
    const byId = new Map<number, ErrorEntry>();
    for (const error of lists.flat()) byId.set(error.id, error);
    return [...byId.values()].sort((a, b) => b.id - a.id);
}

/** The errors, newest first, optionally narrowed by `filter` on the server. */
export async function getErrors(
    filter: ErrorFilter,
    before: number | undefined,
    signal: AbortSignal,
): Promise<ErrorPage> {
    const params: Record<string, string> = { limit: String(PAGE_SIZE) };
    if (filter.search.trim()) params.search = filter.search.trim();
    if (filter.status) params.status = filter.status;
    if (filter.since) params.since = startOfDay(filter.since).toISOString();
    if (filter.until) params.until = endOfDay(filter.until).toISOString();
    if (before !== undefined) params.before = String(before);
    return (await api.get<ErrorPage>("/api/errors/", { params, signal })).data;
}

export async function getError(pk: number, signal: AbortSignal): Promise<ErrorDetail> {
    return (await api.get<ErrorDetail>(`/api/errors/${pk}/`, { signal })).data;
}

/** Marks the error as read by the user; the server refuses (409) if somebody did before. */
export async function markErrorRead(pk: number): Promise<ErrorDetail> {
    return (await api.post<ErrorDetail>(`/api/errors/${pk}/read/`)).data;
}
