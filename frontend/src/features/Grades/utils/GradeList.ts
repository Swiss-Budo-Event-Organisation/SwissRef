import { getRequest } from "../../../lib/api";
import { GradeType } from "./Grades";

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
