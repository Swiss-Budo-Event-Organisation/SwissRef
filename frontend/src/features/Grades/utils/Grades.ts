import i18n from "../../../i18n";
import { getRequest } from "../../../lib/api";

/**
 * A grade as the user may see it. The notes the user may not read are left
 * out by the server.
 */
/** An exam a grade counts for. */
export type GradeExamType = {
    id: number;
    license: number;
    license_name: string;
    date: string;
    passed: boolean;
};

export type GradeType = {
    id: number;
    /** Null for the grade of an exam held outside an event. */
    event: number | null;
    event_name: string | null;
    event_start: string | null;
    referee: number;
    referee_name: string;
    /** A decimal number from 1 to 10, e.g. "8.50"; null for a grade with notes only. */
    grade: string | null;
    entered_by: number | null;
    entered_by_name: string | null;
    /** The exams this grade counts for: an exam at an event shares its grade. */
    examinations: GradeExamType[];
    created: string;
    modified: string;
    /** For the admins and head referees of the event and staff members. */
    admin_note?: string;
    /** Also for the graded referee. */
    feedback_note?: string;
    /** For the graded referee only. */
    personal_note?: string;
    can_edit_grade: boolean;
    can_edit_admin_note: boolean;
    can_edit_personal_note: boolean;
    /** With the delete permission; deleting only marks the grade deleted. */
    can_delete: boolean;
};

export type Attendance = "attended" | "no_show" | "cancelled";

/** The exam recorded for an exam candidate at the competition. */
export type ExamResultType = {
    id: number;
    license: number;
    license_name: string;
    passed: boolean;
};

export type AttendanceRowType = {
    application: number;
    referee: number;
    name: string;
    role: string;
    role_display: string;
    /** False for referees added to the attendance without an invitation. */
    invited: boolean;
    status: number;
    status_display: string;
    /** Null while the attendance is not confirmed. */
    attendance: Attendance | null;
    /** Attended another day of the event, so the grade stays without this day. */
    attended_other_day: boolean;
    can_grade: boolean;
    /** The grade or exam was recorded more than four weeks ago: read only, except for staff members. */
    locked: boolean;
    grade: GradeType | null;
    exam: ExamResultType | null;
    /** For exam candidates: the license they take by default, the next higher one. */
    next_license: number | null;
};

export type AttendanceOverviewType = {
    competition: {
        id: number;
        event: number;
        event_name: string;
        start: string;
        end: string;
        days: number;
        /** The license exam candidates take by default. */
        desired_level: number;
    };
    /** False for observers: they enter grades but don't confirm the attendance. */
    can_confirm_attendance: boolean;
    can_edit_admin_note: boolean;
    /** False for head referees who aren't observers: they confirm the attendance but don't grade. */
    can_enter_grades: boolean;
    /** The licenses whose exams the user may record: those of their examiner groups. */
    examinable_licenses: number[];
    /** In alphabetical order by surname. */
    referees: AttendanceRowType[];
    /** After saving the attendance: whose grade or exam was removed. */
    removed_grades?: string[];
};

/** The attendance as a viewer of the category reads it. */
export type ReadOnlyAttendanceType = {
    read_only: true;
    competition: Pick<AttendanceOverviewType["competition"], "id" | "event" | "event_name" | "start">;
    referees: { application: number; name: string; role_display: string; attendance: Attendance | null }[];
};

export const EXAM_CANDIDATE = "exam_candidate";
export const MIN_GRADE = 1;
export const MAX_GRADE = 10;

/** The grade as the server takes it, or null for an empty field. */
export function normalizeGrade(value: string): string | null {
    const trimmed = value.trim().replace(",", ".");
    return trimmed === "" ? null : trimmed;
}

/** What's wrong with a typed grade, or null if it is fine (or empty). */
export function gradeError(value: string): string | null {
    const grade = normalizeGrade(value);
    if (grade === null) return null;
    if (!/^\d{1,2}(\.\d{1,2})?$/.test(grade)) {
        return i18n.t("grades:grades.decimals");
    }
    const number = Number(grade);
    if (number < MIN_GRADE || number > MAX_GRADE) {
        return i18n.t("grades:grades.range", { min: MIN_GRADE, max: MAX_GRADE });
    }
    return null;
}

export function attendanceUrl(competition: number) {
    return `/api/competition/${competition}/attendance/`;
}

export async function getAttendance(
    competition: number,
    signal: AbortSignal,
): Promise<AttendanceOverviewType | ReadOnlyAttendanceType> {
    return getRequest(attendanceUrl(competition), signal);
}

/** A grade with minimal information, as every logged-in user may read it: the score, and who got it. */
export type PublicGradeType = {
    id: number;
    event: number | null;
    event_name: string | null;
    event_start: string | null;
    referee: number;
    referee_name: string;
    grade: string;
};

/** The grades given at an event: the endpoint returns the fields the user may read, here only the minimum is used. */
export async function getEventGrades(event: number, signal: AbortSignal): Promise<PublicGradeType[]> {
    const page: { results: PublicGradeType[] } = await getRequest(`/api/grades/?event=${event}&page_size=200`, signal);
    return page.results;
}

export async function getOwnGrades(signal: AbortSignal): Promise<GradeType[]> {
    return getRequest("/api/grades/user/", signal);
}
