import { api } from "../../../lib/api";

export type TaskRun = {
    id: number;
    task_id: string;
    task_name: string;
    status: string;
    worker: string | null;
    date_created: string;
    date_started: string | null;
    date_done: string | null;
    result: string;
    traceback: string;
};

export type TaskRunPage = { results: TaskRun[]; next_before: number | null };

export type Schedule = {
    id: number;
    name: string;
    task: string;
    enabled: boolean;
    schedule: string;
    last_run_at: string | null;
    total_run_count: number;
    one_off: boolean;
};

/** The states of a run, by the code Celery uses. */
export const STATUSES = ["PENDING", "STARTED", "RETRY", "SUCCESS", "FAILURE", "REVOKED"] as const;
export type RunStatus = (typeof STATUSES)[number];

/** The runs of a page; the server's default. */
export const PAGE_SIZE = 20;

/** What narrows the runs; an empty text means any. */
export type RunFilter = {
    status: string;
    /** Part of the task's name. */
    search: string;
    /** First and last day (YYYY-MM-DD) the run was queued. */
    since: string;
    until: string;
};

export const NO_RUN_FILTER: RunFilter = { status: "", search: "", since: "", until: "" };

/** The runs, newest first, optionally narrowed by `filter`. */
export async function getRuns(
    filter: RunFilter,
    before: number | undefined,
    signal: AbortSignal,
): Promise<TaskRunPage> {
    const params: Record<string, string> = { limit: String(PAGE_SIZE) };
    if (filter.status) params.status = filter.status;
    if (filter.search.trim()) params.search = filter.search.trim();
    if (filter.since) params.since = filter.since;
    // The whole last day counts.
    if (filter.until) params.until = `${filter.until}T23:59:59`;
    if (before !== undefined) params.before = String(before);
    return (await api.get<TaskRunPage>("/api/worker/runs/", { params, signal })).data;
}

export async function getSchedules(signal: AbortSignal): Promise<Schedule[]> {
    return (await api.get<Schedule[]>("/api/worker/schedules/", { signal })).data;
}

export async function setScheduleEnabled(id: number, enabled: boolean): Promise<Schedule> {
    return (await api.patch<Schedule>(`/api/worker/schedules/${id}/`, { enabled })).data;
}

/** Queues the periodic task now. */
export async function runSchedule(id: number): Promise<{ task_id: string }> {
    return (await api.post<{ task_id: string }>(`/api/worker/schedules/${id}/run/`)).data;
}
