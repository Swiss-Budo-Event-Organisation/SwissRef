import { errorCode, errorDetail, responseData } from "../../../lib/errors";
import api, { getRequest } from "../../../lib/api";

/** An examination as the list and the detail view show it. */
export type ExaminationRow = {
    id: number;
    candidate: number;
    candidate_name: string;
    license: number;
    license_name: string;
    chief_examiner: number | null;
    chief_examiner_name: string | null;
    /** ISO date, such as "2026-05-01". */
    date: string;
    competition: number | null;
    event: number | null;
    event_name: string | null;
    address: number | null;
    grade: number | null;
    /** The number of the linked grade, e.g. "8.50". */
    grade_value: string | null;
    passed: boolean;
    created: string;
    /** The linked grade's notes, only for those who may read them. */
    feedback_note?: string;
    admin_note?: string;
    /** Detail view only: whether the user may change the exam. */
    can_edit?: boolean;
};

export type ExaminationPage = {
    count: number;
    next: string | null;
    previous: string | null;
    results: ExaminationRow[];
};

/** What the examination pages may offer the user. */
export type ExaminationOptions = {
    can_view: boolean;
    can_add: boolean;
    /** The licenses the user may record examinations for. */
    examinable_licenses: number[];
};

export type ExaminationResult = "" | "passed" | "failed";

/** What narrows the list; empty means any. Dates are YYYY-MM-DD. */
export type ExaminationFilter = {
    search: string;
    license: number[];
    result: ExaminationResult;
    date_after: string;
    date_before: string;
};

export const NO_FILTER: ExaminationFilter = { search: "", license: [], result: "", date_after: "", date_before: "" };

export function isEmptyFilter(filter: ExaminationFilter): boolean {
    return (
        !filter.search.trim() &&
        filter.license.length === 0 &&
        !filter.result &&
        !filter.date_after &&
        !filter.date_before
    );
}

/** Whether the exam matches the filter, as the server would decide it (names are matched as shown). */
export function matchesFilter(exam: ExaminationRow, filter: ExaminationFilter): boolean {
    const names = `${exam.candidate_name} ${exam.chief_examiner_name ?? ""}`.toLowerCase();
    const words = filter.search.toLowerCase().split(/\s+/).filter(Boolean);
    return (
        words.every((word) => names.includes(word)) &&
        (filter.license.length === 0 || filter.license.includes(exam.license)) &&
        (!filter.result || exam.passed === (filter.result === "passed")) &&
        (!filter.date_after || exam.date >= filter.date_after) &&
        (!filter.date_before || exam.date <= filter.date_before)
    );
}

/** The query string of a page of the list matching the filter. */
export function examinationQuery(page: number, filter: ExaminationFilter): string {
    const params = new URLSearchParams();
    if (filter.search.trim()) params.append("search", filter.search.trim());
    filter.license.forEach((license) => params.append("license", String(license)));
    if (filter.result) params.append("result", filter.result);
    if (filter.date_after) params.append("date_after", filter.date_after);
    if (filter.date_before) params.append("date_before", filter.date_before);
    if (page > 1) params.append("page", String(page));
    const query = params.toString();
    return query ? `?${query}` : "";
}

export async function getExaminationPage(
    page: number,
    filter: ExaminationFilter,
    signal: AbortSignal,
): Promise<ExaminationPage> {
    return getRequest(`/api/examinations/${examinationQuery(page, filter)}`, signal);
}

export async function getExamination(pk: number, signal: AbortSignal): Promise<ExaminationRow> {
    return getRequest(`/api/examinations/${pk}/`, signal);
}

export async function getExaminationOptions(signal: AbortSignal): Promise<ExaminationOptions> {
    return getRequest("/api/examinations/options/", signal);
}

/** What the form to record an examination sends. */
export type NewExamination = {
    candidate: number;
    license: number;
    chief_examiner: number | null;
    date: string;
    /** The event the exam was taken at; the server takes its address and competition. */
    event: number | null;
    passed: boolean;
    new_grade: string | null;
    new_feedback_note: string;
    new_admin_note: string;
    /** The day to record as attended, if the candidate has no attendance at the event yet. */
    attended_competition?: number;
};

/** A day of an event whose attendance the user may confirm. */
export type AttendanceDay = { id: number; start: string };

export async function createExamination(data: NewExamination): Promise<ExaminationRow> {
    return (await api.post("/api/examinations/", data)).data;
}

/** Changes the examination `pk` through the endpoint that records them; the candidate stays. */
export async function updateExamination(pk: number, data: Partial<Omit<NewExamination, "candidate">>) {
    return (await api.patch("/api/examinations/", { id: pk, ...data })).data as ExaminationRow;
}

/** What the server refused for want of attendance, and the days to choose from. */
export type MissingAttendance = {
    message: string;
    days: AttendanceDay[];
    data: NewExamination | Partial<Omit<NewExamination, "candidate">>;
};

/** Read the refusal of a grade, if the user may confirm a day of attendance. */
export function missingAttendance(error: unknown, data: MissingAttendance["data"]): MissingAttendance | null {
    if (errorCode(error) !== "attendance_required") return null;
    const days = (responseData(error) as { days: AttendanceDay[] }).days;
    return days.length > 0 ? { message: errorDetail(error) ?? "", days, data } : null;
}
