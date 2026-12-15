import { getRequest } from "../../../lib/api";
import { GradeType } from "./Grades";

/** Fewer shown grades than this are looked up on the server as well. */
export const MIN_SHOWN_GRADES = 3;

export type GradePage = {
    count: number;
    next: string | null;
    previous: string | null;
    results: GradeType[];
};

export type GradeKind = "" | "event" | "exam";
export type GradeValue = "" | "yes" | "no";

/** What narrows the list; empty means any. Dates are YYYY-MM-DD. */
export type GradeFilter = {
    search: string;
    kind: GradeKind;
    has_value: GradeValue;
    date_after: string;
    date_before: string;
};

export const NO_GRADE_FILTER: GradeFilter = { search: "", kind: "", has_value: "", date_after: "", date_before: "" };

export function isEmptyGradeFilter(filter: GradeFilter): boolean {
    return !filter.search.trim() && !filter.kind && !filter.has_value && !filter.date_after && !filter.date_before;
}

/** The query string of a page of the list matching the filter. */
export function gradeQuery(page: number, filter: GradeFilter): string {
    const params = new URLSearchParams();
    if (filter.search.trim()) params.append("search", filter.search.trim());
    if (filter.kind) params.append("kind", filter.kind);
    if (filter.has_value) params.append("has_value", filter.has_value);
    if (filter.date_after) params.append("date_after", filter.date_after);
    if (filter.date_before) params.append("date_before", filter.date_before);
    if (page > 1) params.append("page", String(page));
    const query = params.toString();
    return query ? `?${query}` : "";
}

export async function getGradePage(page: number, filter: GradeFilter, signal: AbortSignal): Promise<GradePage> {
    return getRequest(`/api/grades/${gradeQuery(page, filter)}`, signal);
}

export async function getGrade(pk: number, signal: AbortSignal): Promise<GradeType> {
    return getRequest(`/api/grades/${pk}/`, signal);
}

export type GradeOptions = { can_list: boolean };

/** Whether the user may open the list of all grades. */
export async function getGradeOptions(signal: AbortSignal): Promise<GradeOptions> {
    return getRequest("/api/grades/options/", signal);
}

/** The day a grade is for (YYYY-MM-DD): its event's, else the date of its exam. */
export function gradeDay(grade: GradeType): string | null {
    const date = grade.event_start ?? grade.examinations[0]?.date ?? null;
    return date ? date.slice(0, 10) : null;
}

/** Whether a loaded grade matches the filter, as the server would decide. */
export function matchesGradeFilter(grade: GradeType, filter: GradeFilter): boolean {
    const text = `${grade.referee_name} ${grade.event_name ?? ""}`.toLowerCase();
    if (
        !filter.search
            .toLowerCase()
            .split(/\s+/)
            .filter(Boolean)
            .every((word) => text.includes(word))
    )
        return false;
    if (filter.kind === "event" && grade.event == null) return false;
    if (filter.kind === "exam" && grade.event != null) return false;
    if (filter.has_value === "yes" && grade.grade == null) return false;
    if (filter.has_value === "no" && grade.grade != null) return false;
    const day = gradeDay(grade);
    if (filter.date_after && (!day || day < filter.date_after)) return false;
    if (filter.date_before && (!day || day > filter.date_before)) return false;
    return true;
}
