import { waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi, type Mock } from "vitest";
import api from "../../../lib/api";
import { queryKeys } from "../../../lib/queryKeys";
import { createTestQueryClient } from "../../../test/utils";
import type { ProfileType } from "../utils/User";
import { saveAccountSetting } from "./saveAccountSetting";

vi.mock("../../../lib/api", () => {
    const api = { get: vi.fn(), post: vi.fn(), put: vi.fn(), patch: vi.fn(), delete: vi.fn() };
    return { default: api, api, getRequest: vi.fn() };
});

const profile = {
    id: 7,
    username: "john",
    first_name: "John",
    account: { onboarded: true, language: "en", theme: "light" },
} as unknown as ProfileType;

describe("saveAccountSetting", () => {
    beforeEach(() => vi.clearAllMocks());

    it("saves the setting on the profile and shows it in the cached profile at once", () => {
        (api.patch as Mock).mockResolvedValue({ data: {} });
        const client = createTestQueryClient();
        client.setQueryData(queryKeys.fullProfile(7), profile);

        saveAccountSetting(client, 7, { theme: "dark" });

        expect(api.patch).toHaveBeenCalledWith("/api/user/7/", { account: { theme: "dark" } });
        expect(client.getQueryData<ProfileType>(queryKeys.fullProfile(7))?.account).toEqual({
            onboarded: true,
            language: "en",
            theme: "dark",
        });
    });

    it("saves the setting when the profile isn't loaded, without making one up", () => {
        (api.patch as Mock).mockResolvedValue({ data: {} });
        const client = createTestQueryClient();

        saveAccountSetting(client, 7, { language: "fr" });

        expect(api.patch).toHaveBeenCalledWith("/api/user/7/", { account: { language: "fr" } });
        expect(client.getQueryData(queryKeys.fullProfile(7))).toBeUndefined();
    });

    it("loads the profile again when the setting could not be saved", async () => {
        (api.patch as Mock).mockRejectedValue(new Error("Network Error"));
        const client = createTestQueryClient();
        client.setQueryData(queryKeys.fullProfile(7), profile);
        const invalidate = vi.spyOn(client, "invalidateQueries");

        saveAccountSetting(client, 7, { theme: "dark" });

        await waitFor(() => expect(invalidate).toHaveBeenCalledWith({ queryKey: queryKeys.fullProfile(7) }));
        expect(client.getQueryState(queryKeys.fullProfile(7))?.isInvalidated).toBe(true);
    });

    it("cancels a profile request on its way, which would bring back the old value", () => {
        (api.patch as Mock).mockResolvedValue({ data: {} });
        const client = createTestQueryClient();
        client.setQueryData(queryKeys.fullProfile(7), profile);
        const cancel = vi.spyOn(client, "cancelQueries");

        saveAccountSetting(client, 7, { language: "de" });

        expect(cancel).toHaveBeenCalledWith({ queryKey: queryKeys.fullProfile(7) });
    });

    it("sets the cached profile again once saved, over an older answer that arrived meanwhile", async () => {
        let finish: (value: unknown) => void = () => {};
        (api.patch as Mock).mockReturnValue(new Promise((resolve) => (finish = resolve)));
        const client = createTestQueryClient();
        client.setQueryData(queryKeys.fullProfile(7), profile);

        saveAccountSetting(client, 7, { language: "de" });
        client.setQueryData(queryKeys.fullProfile(7), profile); // the old answer
        finish({ data: {} });

        await waitFor(() =>
            expect(client.getQueryData<ProfileType>(queryKeys.fullProfile(7))?.account?.language).toBe("de"),
        );
    });
});
