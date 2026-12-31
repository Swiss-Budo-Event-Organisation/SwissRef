import { describe, expect, it } from "vitest";
import {
    addDays,
    buildEventPayload,
    categoryOptions,
    dayHasContent,
    duration,
    emptyAccommodation,
    emptyCompetitionDay,
    emptyEventForm,
    eventToForm,
    formChanged,
    hasErrors,
    invitedDaysWithChangedCategories,
    nextCompetitionDay,
    nowLocal,
    parseServerErrors,
    validateEventForm,
    type EventForm,
} from "./EventForm";

function filledForm(): EventForm {
    const form = emptyEventForm();
    form.name = " Swiss Open ";
    form.location = "3";
    form.competitions = [
        {
            ...emptyCompetitionDay(),
            date: "2030-12-01",
            startTime: "08:30",
            endTime: "18:00",
            category: [1, 2],
            invitor: "7",
            minimumLevel: "1",
            desiredLevel: "2",
            referees: "12",
            applicationOpen: "2030-10-01T00:00",
            applicationClose: "2030-11-15T23:59",
        },
    ];
    return form;
}

describe("dates and durations", () => {
    it("adds days across month and year ends", () => {
        expect(addDays("2030-12-31", 1)).toBe("2031-01-01");
        expect(addDays("2030-03-30", 1)).toBe("2030-03-31");
        expect(addDays("", 1)).toBe("");
    });

    it("computes the duration between two times", () => {
        expect(duration("08:30", "18:00")).toBe("09:30:00");
        expect(duration("09:00", "09:00")).toBeNull();
        expect(duration("10:00", "09:00")).toBeNull();
    });

    it("copies a day to the following day", () => {
        const day = filledForm().competitions[0];
        const next = nextCompetitionDay(day);
        expect(next.key).not.toBe(day.key);
        expect(next.date).toBe("2030-12-02");
        expect(next.applicationOpen).toBe("2030-10-01T00:00");
        expect(next.applicationClose).toBe("2030-11-15T23:59");
        expect(next.category).toEqual([1, 2]);
        expect(next.category).not.toBe(day.category);
        expect(next.invitor).toBe("7");
    });
});

describe("nowLocal", () => {
    it("formats the local time for datetime-local inputs", () => {
        expect(nowLocal(new Date(2030, 0, 5, 7, 3, 59))).toBe("2030-01-05T07:03");
    });
});

describe("categoryOptions", () => {
    it("orders categories as a tree", () => {
        const options = categoryOptions([
            { id: 3, name: "Region 1", parent: 1 },
            { id: 1, name: "National", parent: null },
            { id: 4, name: "Adapted Judo", parent: null },
            { id: 5, name: "Orphan", parent: 99 },
        ]);
        expect(options).toEqual([
            { value: 1, label: "National", level: 0 },
            { value: 3, label: "Region 1", level: 1 },
            { value: 4, label: "Adapted Judo", level: 0 },
            { value: 5, label: "Orphan", level: 0 },
        ]);
    });
});

describe("validateEventForm", () => {
    it("accepts a complete form", () => {
        expect(hasErrors(validateEventForm(filledForm()))).toBe(false);
    });

    it("reports missing fields per day", () => {
        const form = filledForm();
        form.name = "";
        form.competitions.push(emptyCompetitionDay());
        const errors = validateEventForm(form);
        expect(errors.event.name).toBeDefined();
        expect(errors.competitions[0]).toBeUndefined();
        expect(Object.keys(errors.competitions[1]).sort()).toEqual(["category", "date", "desiredLevel", "invitor"]);
    });

    it("refuses a date that names no day and a time without its date", () => {
        const form = filledForm();
        form.competitions[0].date = "31/2/2030";
        form.competitions[0].applicationOpen = "T08:00";
        form.accommodations = [
            { ...emptyAccommodation(), name: "Hotel", street: "Main", city: "Bern", start: "2030-12-01T" },
        ];
        const errors = validateEventForm(form);
        expect(errors.competitions[0].date?.[0]).toMatch(/^Enter the date as \d{2}\/\d{2}\/\d{4}\.$/);
        expect(errors.competitions[0].applicationOpen?.[0]).toMatch(/and a time\.$/);
        expect(errors.accommodations[0].start?.[0]).toMatch(/and a time\.$/);
        expect(nextCompetitionDay(form.competitions[0]).date).toBe("31/2/2030");
    });

    it("checks the new location and registration dates", () => {
        const form = filledForm();
        form.locationMode = "new";
        form.competitions[0].applicationClose = "2030-12-01T10:00";
        const errors = validateEventForm(form);
        expect(Object.keys(errors.newLocation).sort()).toEqual(["city", "name", "street"]);
        expect(errors.competitions[0].applicationClose).toEqual(["Registration must close before the start."]);
    });

    it("requires the venue name, street and city of a new location, even when only blanks are entered", () => {
        const form = filledForm();
        form.locationMode = "new";
        form.newLocation = { ...form.newLocation, name: " ", street: " ", city: " " };
        expect(Object.keys(validateEventForm(form).newLocation).sort()).toEqual(["city", "name", "street"]);
    });

    it("leaves the house number, postal code and country of a new location optional", () => {
        const form = filledForm();
        form.locationMode = "new";
        form.newLocation = {
            ...form.newLocation,
            name: "Hall",
            street: "Main",
            houseNumber: "",
            areaCode: "",
            city: "Bern",
            country: "",
        };
        expect(validateEventForm(form).newLocation).toEqual({});
        expect(buildEventPayload(form).new_location?.address).toEqual({
            street: "Main",
            house_number: "",
            area_code: "",
            city: "Bern",
            country: "",
        });
    });
});

describe("buildEventPayload", () => {
    it("builds the request for an existing location", () => {
        expect(buildEventPayload(filledForm())).toEqual({
            name: "Swiss Open",
            info: "",
            status: 0,
            location: 3,
            competitions: [
                {
                    id: null,
                    start: "2030-12-01T08:30",
                    duration: "09:30:00",
                    category: [1, 2],
                    invitor: 7,
                    minimum_level: 1,
                    desired_level: 2,
                    competition_fields: null,
                    referees: 12,
                    observers: null,
                    application: true,
                    application_open: "2030-10-01T00:00",
                    application_close: "2030-11-15T23:59",
                    info: "",
                },
            ],
            accommodations: [],
        });
    });

    it("sends the accommodations with their address", () => {
        const form = filledForm();
        form.accommodations = [
            {
                ...emptyAccommodation(),
                id: 5,
                name: " Hotel ",
                type: "10",
                start: "2030-11-30T15:00",
                street: "Lake Street",
                city: "Bern",
            },
        ];
        expect(buildEventPayload(form).accommodations).toEqual([
            {
                id: 5,
                name: "Hotel",
                type: 10,
                start: "2030-11-30T15:00",
                end: null,
                info: "",
                address: {
                    street: "Lake Street",
                    house_number: "",
                    area_code: "",
                    city: "Bern",
                    country: "Switzerland",
                },
            },
        ]);
    });

    it("checks the accommodations before saving", () => {
        const form = filledForm();
        const hotel = { ...emptyAccommodation(), name: "Hotel", street: "Main", city: "Bern" };
        form.accommodations = [
            { ...hotel, start: "2030-12-02T10:00", end: "2030-12-01T10:00" },
            { ...emptyAccommodation(), name: "hotel" },
        ];
        const errors = validateEventForm(form);
        expect(errors.accommodations[0]).toEqual({ end: [expect.any(String)] });
        expect(Object.keys(errors.accommodations[1]).sort()).toEqual(["city", "name", "street"]);
    });

    it("sends a new location and drops registration dates when closed", () => {
        const form = filledForm();
        form.locationMode = "new";
        form.newLocation = { ...form.newLocation, name: "Hall", street: "Main", city: "Bern" };
        form.competitions[0].application = false;
        form.competitions[0].minimumLevel = "";
        expect(hasErrors(validateEventForm(form))).toBe(false);
        const payload = buildEventPayload(form);
        expect(payload.competitions[0].minimum_level).toBeNull();
        expect(payload).not.toHaveProperty("location");
        expect(payload.new_location?.address).toEqual({
            street: "Main",
            house_number: "",
            area_code: "",
            city: "Bern",
            country: "Switzerland",
        });
        expect(payload.competitions[0].application_open).toBeNull();
        expect(payload.competitions[0].application_close).toBeNull();
    });
});

describe("eventToForm", () => {
    const competition = {
        id: 4,
        event: 1,
        category: [1, 2],
        competition_fields: null,
        invitor: 7,
        desired_level: 2,
        minimum_level: null,
        start: "2030-12-01T08:30:00+01:00",
        info: "Seniors",
        observers: 3,
        referees: null,
        duration: "09:30:00",
        application: true,
        application_open: "2030-10-01T00:00:00+02:00",
        application_close: null,
        modified: "2030-01-01T00:00:00+01:00",
    };

    it("turns a saved event into the edit form", () => {
        const form = eventToForm({
            id: 1,
            name: "Swiss Open",
            info: "",
            location: 3,
            status: 1,
            competitions: [competition],
        });
        expect(form).toMatchObject({ name: "Swiss Open", locationMode: "existing", location: "3", status: "1" });
        const [day] = form.competitions;
        expect(day).toMatchObject({
            id: 4,
            date: "2030-12-01",
            startTime: "08:30",
            endTime: "18:00",
            category: [1, 2],
            invitor: "7",
            minimumLevel: "",
            desiredLevel: "2",
            competitionFields: "",
            observers: "3",
            applicationOpen: "2030-10-01T00:00",
            applicationClose: "",
            info: "Seniors",
        });
        // Sent back unchanged.
        expect(buildEventPayload(form).status).toBe(1);
        expect(buildEventPayload(form).competitions[0]).toMatchObject({
            id: 4,
            start: "2030-12-01T08:30",
            duration: "09:30:00",
            minimum_level: null,
        });
    });

    it("ends long competitions at midnight", () => {
        const form = eventToForm({
            id: 1,
            name: "Marathon",
            info: "",
            location: 3,
            status: 0,
            competitions: [{ ...competition, duration: "1 02:00:00" }],
        });
        expect(form.competitions[0].endTime).toBe("23:59");
    });

    it("copies a saved day as a new one", () => {
        const form = eventToForm({ id: 1, name: "Cup", info: "", location: 3, status: 0, competitions: [competition] });
        expect(nextCompetitionDay(form.competitions[0]).id).toBeNull();
    });
});

describe("event status", () => {
    it("is active for a new event", () => {
        expect(buildEventPayload(emptyEventForm()).status).toBe(0);
    });

    it("sends the chosen status", () => {
        const form = { ...filledForm(), status: "2" };
        expect(buildEventPayload(form).status).toBe(2);
    });

    it("accepts zero for the counts", () => {
        const form = filledForm();
        form.competitions[0] = { ...form.competitions[0], competitionFields: "0", referees: "0", observers: "0" };
        expect(hasErrors(validateEventForm(form))).toBe(false);
        expect(buildEventPayload(form).competitions[0]).toMatchObject({
            competition_fields: 0,
            referees: 0,
            observers: 0,
        });
    });
});

describe("parseServerErrors", () => {
    it("maps nested errors keyed by index", () => {
        const errors = parseServerErrors({
            name: ["Too long."],
            new_location: { name: ["Required."], address: { city: ["Required."] } },
            competitions: { 1: { category: ["Empty."], duration: ["Positive."], non_field_errors: ["Odd."] } },
        });
        expect(errors.event.name).toEqual(["Too long."]);
        expect(errors.newLocation).toEqual({ name: ["Required."], city: ["Required."] });
        expect(errors.competitions).toEqual({ 1: { category: ["Empty."], endTime: ["Positive."] } });
        expect(errors.general).toEqual(["Odd."]);
    });

    it("maps nested errors given as a list", () => {
        const errors = parseServerErrors({ competitions: [{}, { invitor: ["Invalid."] }] });
        expect(errors.competitions).toEqual({ 1: { invitor: ["Invalid."] } });
        expect(parseServerErrors({ competitions: ["Empty."] }).general).toEqual(["Empty."]);
    });

    it("maps the errors of the accommodations and their addresses", () => {
        const errors = parseServerErrors({
            accommodations: [{}, { end: ["Before."], address: { house_number: ["Long."] } }],
        });
        expect(errors.accommodations).toEqual({ 1: { end: ["Before."], houseNumber: ["Long."] } });
        expect(parseServerErrors({ accommodations: ["Requested."] }).general).toEqual(["Requested."]);
    });

    it("falls back to a general message", () => {
        expect(parseServerErrors("Server error").general).toHaveLength(1);
    });
});

describe("dayHasContent", () => {
    it("is false only for a new, untouched day", () => {
        expect(dayHasContent(emptyCompetitionDay())).toBe(false);
        expect(dayHasContent({ ...emptyCompetitionDay(), info: "Juniors" })).toBe(true);
        expect(dayHasContent({ ...emptyCompetitionDay(), category: [1] })).toBe(true);
        expect(dayHasContent({ ...emptyCompetitionDay(), id: 3 })).toBe(true);
    });
});

describe("formChanged", () => {
    it("ignores the keys of the days but sees every change", () => {
        const initial = emptyEventForm();
        expect(formChanged(initial, emptyEventForm())).toBe(false);
        expect(formChanged(initial, { ...initial, name: "Swiss Open" })).toBe(true);
        expect(formChanged(initial, { ...initial, competitions: [] })).toBe(true);
    });
});

describe("invitedDaysWithChangedCategories", () => {
    const day = {
        id: 4,
        event: 1,
        category: [1, 2],
        competition_fields: null,
        invitor: 7,
        desired_level: 2,
        minimum_level: null,
        start: "2030-12-01T08:30:00+01:00",
        info: "",
        observers: null,
        referees: null,
        duration: "09:30:00",
        application: true,
        application_open: null,
        application_close: null,
        modified: "2030-01-01T00:00:00+01:00",
    };
    const event = (invitationSent: boolean) => ({
        id: 1,
        name: "Cup",
        info: "",
        location: 3,
        status: 0 as const,
        competitions: [{ ...day, invitation_sent: invitationSent }],
    });

    function withCategories(form: EventForm, category: number[]): EventForm {
        return { ...form, competitions: form.competitions.map((d) => ({ ...d, category })) };
    }

    it("names the invited days whose categories change", () => {
        const initial = eventToForm(event(true));
        expect(invitedDaysWithChangedCategories(event(true), initial, withCategories(initial, [1]))).toHaveLength(1);
        expect(invitedDaysWithChangedCategories(event(true), initial, withCategories(initial, [2, 1]))).toEqual([]);
    });

    it("ignores days without a sent invitation and new events", () => {
        const initial = eventToForm(event(false));
        expect(invitedDaysWithChangedCategories(event(false), initial, withCategories(initial, [3]))).toEqual([]);
        const form = withCategories(filledForm(), [3]);
        expect(invitedDaysWithChangedCategories(undefined, filledForm(), form)).toEqual([]);
    });
});

describe("parseServerErrors of accommodations", () => {
    it("lists errors of the whole list above the form", () => {
        expect(parseServerErrors({ accommodations: ["Two have the same name."] }).general).toEqual([
            "Two have the same name.",
        ]);
    });

    it("puts errors at the accommodation and field they belong to", () => {
        const errors = parseServerErrors({
            accommodations: { "1": { name: "Taken.", address: { house_number: ["Too long."] }, extra: ["Other."] } },
        });
        expect(errors.accommodations).toEqual({ 1: { name: ["Taken."], houseNumber: ["Too long."] } });
        expect(errors.general).toEqual(["Other."]);
    });

    it("reads a list with an entry per accommodation", () => {
        const errors = parseServerErrors({ accommodations: [{}, { city: ["Required."] }] });
        expect(errors.accommodations[1]).toEqual({ city: ["Required."] });
    });
});
