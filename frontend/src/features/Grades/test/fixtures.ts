import { AttendanceOverviewType, AttendanceRowType, GradeType } from "../utils/Grades";

/** Anna Arm's grade at the Swiss Open, entered by Hanna Head, with nothing to edit. */
export function grade(overrides: Partial<GradeType> = {}): GradeType {
    return {
        id: 5,
        event: 1,
        event_name: "Swiss Open",
        event_start: "2030-12-01T09:00",
        referee: 8,
        referee_name: "Anna Arm",
        grade: "8.50",
        entered_by: 7,
        entered_by_name: "Hanna Head",
        examinations: [],
        created: "2030-12-01T18:00",
        modified: "2030-12-01T18:00",
        can_edit_grade: false,
        can_edit_admin_note: false,
        can_edit_personal_note: false,
        can_delete: false,
        ...overrides,
    };
}

export function row(overrides: Partial<AttendanceRowType> = {}): AttendanceRowType {
    return {
        application: 11,
        referee: 8,
        name: "Anna Arm",
        role: "referee",
        role_display: "Referee",
        invited: true,
        status: 2,
        status_display: "Invited",
        attendance: null,
        attended_other_day: false,
        can_grade: true,
        locked: false,
        grade: null,
        exam: null,
        next_license: null,
        ...overrides,
    };
}

export function overview(referees: AttendanceRowType[], overrides: Partial<AttendanceOverviewType> = {}) {
    return {
        competition: {
            id: 3,
            event: 1,
            event_name: "Swiss Open",
            start: "2030-12-01T09:00",
            end: "2030-12-01T17:00",
            days: 1,
            desired_level: 2,
        },
        can_confirm_attendance: true,
        can_edit_admin_note: true,
        can_enter_grades: true,
        examinable_licenses: [2],
        referees,
        ...overrides,
    } as AttendanceOverviewType;
}

/** Anna, Eva (exam candidate) and Hanna (head referee, the user), by surname. */
export function sample(attendance: AttendanceRowType["attendance"] = null) {
    return overview([
        row({ attendance }),
        row({
            application: 12,
            referee: 9,
            name: "Eva Exam",
            role: "exam_candidate",
            role_display: "Exam candidate",
            attendance,
            next_license: 2,
        }),
        row({
            application: 10,
            referee: 7,
            name: "Hanna Head",
            role: "head_referee",
            role_display: "Head referee",
            attendance,
            can_grade: false,
        }),
    ]);
}
