import { AssignmentCompetition, AssignmentData, AssignmentRow } from "../utils/Assignment";

export function competition(overrides: Partial<AssignmentCompetition> = {}): AssignmentCompetition {
    return {
        id: 1,
        event: 10,
        event_name: "Swiss Cup",
        location: "Bern",
        categories: ["Kata"],
        start: "2030-03-14T09:00:00+01:00",
        end: "2030-03-14T12:00:00+01:00",
        needed: 2,
        invitor: 7,
        applied: 2,
        picked: 0,
        sent: null,
        has_draft: false,
        ...overrides,
    };
}

export function row(overrides: Partial<AssignmentRow> = {}): AssignmentRow {
    return {
        referee: 1,
        name: "Anna Arm",
        license: { name: "Regional", level: 3 },
        place: "3011 Bern",
        applications: {},
        picked: [],
        invited: [],
        outside_appointments: [],
        ...overrides,
    };
}

const applied = { id: 1, status: 0, status_display: "Applied" };

/** Two competitions at overlapping times, the second with a sent invitation; Anna applied for both. */
export function grid(): AssignmentData {
    return {
        competitions: [
            competition({ id: 1, categories: ["Kata"], needed: 1, picked: 1 }),
            competition({
                id: 2,
                categories: ["Kumite"],
                location: "Thun",
                start: "2030-03-14T10:00:00+01:00",
                end: "2030-03-14T14:00:00+01:00",
                needed: 2,
                sent: "2030-03-01T08:00:00+01:00",
            }),
        ],
        referees: [
            row({
                referee: 1,
                name: "Anna Arm",
                applications: { "1": applied, "2": { ...applied, id: 2 } },
                picked: [1, 2],
                invited: [2],
            }),
            row({
                referee: 2,
                name: "Ben Bein",
                license: null,
                place: null,
                applications: { "1": { ...applied, id: 3 } },
            }),
            row({ referee: 3, name: "Cleo Clinch", applications: { "2": { ...applied, id: 4 } } }),
        ],
    };
}
