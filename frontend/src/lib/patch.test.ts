import { describe, expect, it } from "vitest";
import { createTestQueryClient } from "../test/utils";
import { patchOwnApplication, patchOwnRequest, patchRemove } from "./patch";
import { queryKeys } from "./queryKeys";
import { AccommodationRequestType, EventType } from "./types";

const event = (id: number, competition: number) => ({ id, competitions: [{ id: competition }] }) as EventType;

function loadedClient() {
    const client = createTestQueryClient();
    client.setQueryData(queryKeys.events(), [event(1, 10), event(2, 20)]);
    client.setQueryData(queryKeys.event(1), event(1, 10));
    client.setQueryData(queryKeys.eventApplications(1), [{ id: 5 }]);
    return client;
}

describe("patch", () => {
    it("shows the own application in the list and on the event's page", () => {
        const client = loadedClient();
        patchOwnApplication(client, { id: 5, competition: 10, status: 0, can_cancel: true });

        const own = { id: 5, status: 0, can_cancel: true };
        const list = client.getQueryData<EventType[]>(queryKeys.events())!;
        expect(list[0].competitions![0].own_application).toEqual(own);
        expect(list[1].competitions![0].own_application).toBeUndefined();
        expect(client.getQueryData<EventType>(queryKeys.event(1))!.competitions![0].own_application).toEqual(own);
        expect(client.getQueryData(queryKeys.eventApplications(1))).toEqual([{ id: 5 }]);
    });

    it("shows the own accommodation request on its event only", () => {
        const client = loadedClient();
        const request = { id: 3, event: 1 } as AccommodationRequestType;
        patchOwnRequest(client, request);

        const list = client.getQueryData<EventType[]>(queryKeys.events())!;
        expect(list[0].own_accommodation_request).toEqual(request);
        expect(list[1].own_accommodation_request).toBeUndefined();
    });

    it("removes entries from a loaded list and loads nothing that was not there", () => {
        const client = loadedClient();
        patchRemove<EventType>(client, queryKeys.events(), (e) => e.id === 2);
        patchRemove(client, queryKeys.profiles(), () => true);

        expect(client.getQueryData<EventType[]>(queryKeys.events())!.map((e) => e.id)).toEqual([1]);
        expect(client.getQueryData(queryKeys.profiles())).toBeUndefined();
    });
});
