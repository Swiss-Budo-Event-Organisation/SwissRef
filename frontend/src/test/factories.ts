import type { AccommodationOfferType, CompetitionType, EventType, LocationType } from "../lib/types";

/*
 * Factories of the API's objects as the backend sends them. Each returns a
 * fresh object with sensible defaults; pass only the fields the test is about.
 * The fixtures of the whole-app tests (test/app.tsx) are built from these.
 */

export function makeLocation(overrides: Partial<LocationType> = {}): LocationType {
    return { id: 1, name: "Dojo Bern", description: "", address: 5, ...overrides };
}

export function makeCompetition(overrides: Partial<CompetitionType> = {}): CompetitionType {
    return {
        id: 3,
        event: 1,
        category: [1],
        competition_fields: 4,
        invitor: 7,
        desired_level: 2,
        minimum_level: 1,
        start: "2030-12-01T09:00",
        info: "Seniors",
        observers: null,
        referees: 12,
        duration: "08:00:00",
        application: true,
        application_open: null,
        application_close: null,
        modified: "2024-01-01T00:00",
        ...overrides,
    };
}

export function makeEvent(overrides: Partial<EventType> = {}): EventType {
    return {
        id: 1,
        name: "Swiss Open",
        info: "Annual tournament",
        location: makeLocation(),
        slug: "swiss-open",
        creator: null,
        created: "2024-01-01T00:00",
        modified: "2024-01-01T00:00",
        start: "2030-12-01T09:00",
        end: "2030-12-02T18:00",
        ...overrides,
    };
}

export function makeOffer(overrides: Partial<AccommodationOfferType> = {}): AccommodationOfferType {
    return {
        id: 6,
        name: "Hotel Bern",
        start: "2030-11-30T14:00:00+01:00",
        end: "2030-12-02T11:00:00+01:00",
        type: 2,
        type_display: "Double room",
        info: "Breakfast included",
        address: { id: 9, street: "Lake Street", house_number: "1", area_code: "3000", city: "Bern", country: "" },
        ...overrides,
    };
}
