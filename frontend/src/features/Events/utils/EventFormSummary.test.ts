import { describe, expect, it } from "vitest";
import { emptyAccommodation, emptyCompetitionDay, emptyErrors, emptyEventForm } from "./EventForm";
import { summaryItems } from "./EventFormSummary";

const day = emptyCompetitionDay();
const accommodation = emptyAccommodation();
const form = { ...emptyEventForm(), competitions: [day], accommodations: [accommodation] };

describe("summaryItems", () => {
    it("names each field and points at it", () => {
        const errors = {
            ...emptyErrors(),
            event: { name: ["Required"], location: ["Choose one"] },
            newLocation: { city: ["Required"] },
            competitions: { 0: { startTime: ["Too early"] } },
            accommodations: { 0: { houseNumber: ["Too long"] } },
        };
        expect(summaryItems(errors, form, "existing").map(({ target, text }) => [target, text])).toEqual([
            ["event-name", "Name: Required"],
            ["event-location", "Location: Choose one"],
            ["location-city", "New location, City: Required"],
            [`day-${day.key}-start`, expect.stringMatching(/^Day 1, .+: Too early$/)],
            [`accommodation-${accommodation.key}-house-number`, "Accommodation 1, Number: Too long"],
        ]);
    });

    it("points at the venue name while a new location is entered", () => {
        const errors = { ...emptyErrors(), event: { location: ["Required"] } };
        expect(summaryItems(errors, form, "new")[0].target).toBe("location-name");
    });

    it("keeps errors of unknown fields and positions, without a target", () => {
        const errors = {
            ...emptyErrors(),
            event: { colour: ["a"] },
            newLocation: { colour: ["b"] },
            competitions: { 0: { colour: ["c"] }, 5: { date: ["d"] } },
            accommodations: { 0: { colour: ["e"] }, 5: { name: ["f"] } },
        };
        const items = summaryItems(errors, form, "new");
        expect(items.map((item) => item.target)).toEqual([null, null, null, null, null, null]);
        expect(items[0].text).toBe("colour: a");
        expect(items[1].text).toBe("New location, colour: b");
        expect(items[2].text).toBe("Day 1, colour: c");
        expect(items[4].text).toBe("Accommodation 1, colour: e");
    });
});
