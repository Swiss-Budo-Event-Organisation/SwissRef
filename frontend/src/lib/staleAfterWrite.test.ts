import { type InternalAxiosRequestConfig } from "axios";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { createTestQueryClient } from "../test/utils";
import api from "./api";
import { queryKeys } from "./queryKeys";
import { staleAfterWrite } from "./staleAfterWrite";

describe("staleAfterWrite", () => {
    const adapter = api.defaults.adapter;
    const client = createTestQueryClient();
    let stop: () => void;

    beforeEach(() => {
        stop = staleAfterWrite(client);
        client.setQueryData(queryKeys.events(), []);
        api.defaults.adapter = async (config: InternalAxiosRequestConfig) => ({
            data: {},
            status: 200,
            statusText: "OK",
            headers: {},
            config,
        });
    });
    afterEach(() => {
        stop();
        client.clear();
        api.defaults.adapter = adapter;
    });

    const outdated = () => client.getQueryState(queryKeys.events())?.isInvalidated;

    it("keeps the loaded data fresh after reading", async () => {
        await api.get("/api/events/1/");
        expect(outdated()).toBe(false);
    });

    it.each(["post", "put", "patch", "delete"] as const)("marks it outdated after a %s", async (method) => {
        await api[method]("/api/applications/1/");
        expect(outdated()).toBe(true);
        // Kept, to be shown while it is loaded again.
        expect(client.getQueryData(queryKeys.events())).toEqual([]);
    });

    it("keeps it fresh when the server refused the write", async () => {
        api.defaults.adapter = async () => {
            throw new Error("HTTP 400");
        };
        await expect(api.post("/api/applications/")).rejects.toThrow();
        expect(outdated()).toBe(false);
    });
});
