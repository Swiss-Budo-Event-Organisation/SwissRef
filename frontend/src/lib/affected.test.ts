import { describe, expect, it } from "vitest";
import { createTestQueryClient } from "../test/utils";
import { affected, outdate } from "./affected";
import { queryKeys } from "./queryKeys";

const loaded = {
    events: queryKeys.events(),
    pastEvents: queryKeys.pastEvents(),
    event: queryKeys.event(1),
    eventApplications: queryKeys.eventApplications(1),
    otherEvent: queryKeys.event(2),
    applications: queryKeys.ownApplications(7),
    invitation: queryKeys.receivedInvitation(3),
    profiles: queryKeys.profiles(),
    ownProfile: queryKeys.fullProfile(7),
    referees: queryKeys.referees(),
    ownExaminations: queryKeys.ownExaminations(7),
    locations: queryKeys.locations(),
    licenses: queryKeys.licenses(),
    categories: queryKeys.categories(),
};

/** The names of the data that is outdated after a save of this kind. */
function outdatedBy(keys: ReturnType<typeof affected.anyEvent>): string[] {
    const client = createTestQueryClient();
    Object.values(loaded).forEach((key) => client.setQueryData(key, []));
    outdate(client, keys);
    return Object.entries(loaded)
        .filter(([, key]) => client.getQueryState(key)?.isInvalidated)
        .map(([name]) => name);
}

const participation = ["events", "pastEvents", "event", "eventApplications", "applications", "invitation"];

describe("affected", () => {
    it("refreshes one event and the user's own lists for a change of an event", () => {
        expect(outdatedBy(affected.event(1))).toEqual(participation);
    });

    it("refreshes every event when the event is not known", () => {
        expect(outdatedBy(affected.anyEvent())).toEqual([...participation, "otherEvent"].sort(byPosition));
    });

    it("leaves events alone for a new user", () => {
        expect(outdatedBy(affected.newUser())).toEqual(["profiles", "referees"]);
    });

    it("refreshes everything that names users for a change of a user", () => {
        const outdated = outdatedBy(affected.user());
        expect(outdated).toEqual(expect.arrayContaining(["profiles", "ownProfile", "referees", "otherEvent"]));
        expect(outdated).not.toContain("locations");
    });

    it("refreshes the licenses of referees after an examination", () => {
        expect(outdatedBy(affected.examination())).toEqual(
            expect.arrayContaining(["ownExaminations", "profiles", "ownProfile", "event"]),
        );
    });

    it("never refreshes the lookups the frontend cannot change", () => {
        const all = [affected.event(1), affected.user(), affected.examination()].flat();
        const outdated = outdatedBy(all);
        expect(outdated).not.toContain("licenses");
        expect(outdated).not.toContain("categories");
    });
});

/** The order of `loaded`. */
function byPosition(a: string, b: string): number {
    const names = Object.keys(loaded);
    return names.indexOf(a) - names.indexOf(b);
}
