import { license, matchesSearch } from "../../../lib/helper";
import { FeedbackType } from "../../Feedback/utils/Feedback";
import { ExamType, LicenseType } from "../../../lib/types";
import { GradeType } from "./Grades";

/** Which part of the history is shown. */
export type HistoryKind = "all" | "exams" | "grades";

export type HistoryFilter = {
    /** Searched in the event, the license, the notes, the feedback and who entered them. */
    search: string;
    kind: HistoryKind;
    /** A year such as "2030", or "" for every year. */
    year: string;
};

export const NO_HISTORY_FILTER: HistoryFilter = { search: "", kind: "all", year: "" };

export function isFiltered(filter: HistoryFilter): boolean {
    return filter.search.trim() !== "" || filter.kind !== "all" || filter.year !== "";
}

/** The year of an exam, from its date; undefined without one. */
export function examYear(exam: ExamType): string | undefined {
    return exam.date?.slice(0, 4);
}

/**
 * An entry of the grades: a grade, with the contest feedback of its event, or
 * the feedback of an event without a grade.
 */
export type GradeEntry = {
    key: string;
    /** The event, null for the grade of an exam outside an event. */
    event: number | null;
    eventName: string | null;
    /** The date to sort and filter by: of the event, else when the grade was entered. */
    date: string;
    grade?: GradeType;
    feedback: FeedbackType[];
};

/** The grades with the feedback of their events, the latest first. */
export function gradeEntries(grades: GradeType[], feedback: FeedbackType[]): GradeEntry[] {
    const byEvent = new Map<number, FeedbackType[]>();
    feedback.forEach((entry) => {
        const ofEvent = byEvent.get(entry.event);
        if (ofEvent) ofEvent.push(entry);
        else byEvent.set(entry.event, [entry]);
    });
    const entries: GradeEntry[] = grades.map((grade) => {
        const ofEvent = (grade.event !== null && byEvent.get(grade.event)) || [];
        if (grade.event !== null) byEvent.delete(grade.event);
        return {
            key: `grade-${grade.id}`,
            event: grade.event,
            eventName: grade.event_name,
            date: grade.event_start ?? grade.created,
            grade,
            feedback: ofEvent,
        };
    });
    // What is left belongs to events without a grade.
    byEvent.forEach((ofEvent, event) =>
        entries.push({
            key: `event-${event}`,
            event,
            eventName: ofEvent[0].event_name,
            date: ofEvent[0].event_start,
            feedback: ofEvent,
        }),
    );
    return entries.sort((a, b) => b.date.localeCompare(a.date));
}

/** The years with an exam, a grade or feedback, the latest first. */
export function historyYears(exams: ExamType[], entries: GradeEntry[]): string[] {
    const years = new Set<string>();
    exams.forEach((exam) => {
        const year = examYear(exam);
        if (year) years.add(year);
    });
    entries.forEach((entry) => years.add(entry.date.slice(0, 4)));
    return [...years].sort().reverse();
}

function matchesAny(texts: (string | null | undefined)[], search: string): boolean {
    return search.trim() === "" || texts.some((text) => text && matchesSearch(text, search));
}

/** The exams the filter shows, the latest first. */
export function filterExams(exams: ExamType[], filter: HistoryFilter, licenses?: LicenseType[]): ExamType[] {
    if (filter.kind === "grades") return [];
    return exams
        .filter((exam) => filter.year === "" || examYear(exam) === filter.year)
        .filter((exam) => matchesAny([license(exam.license, licenses), exam.feedback_note], filter.search))
        .sort((a, b) => (b.date ?? "").localeCompare(a.date ?? ""));
}

/** The grade entries the filter shows; a match shows the whole entry. */
export function filterGradeEntries(entries: GradeEntry[], filter: HistoryFilter): GradeEntry[] {
    if (filter.kind === "exams") return [];
    return entries
        .filter((entry) => filter.year === "" || entry.date.slice(0, 4) === filter.year)
        .filter(({ eventName, grade, feedback }) =>
            matchesAny(
                [
                    eventName,
                    grade?.entered_by_name,
                    grade?.feedback_note,
                    grade?.personal_note,
                    ...(grade?.examinations.map((exam) => exam.license_name) ?? []),
                    ...feedback.flatMap((given) => [given.comment, given.author_name, given.contest_label]),
                ],
                filter.search,
            ),
        );
}
