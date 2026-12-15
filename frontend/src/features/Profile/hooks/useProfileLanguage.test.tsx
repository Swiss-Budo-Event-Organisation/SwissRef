import { QueryClientProvider } from "@tanstack/react-query";
import { act, renderHook, waitFor } from "@testing-library/react";
import { ReactNode } from "react";
import { beforeEach, describe, expect, it, vi, type Mock } from "vitest";
import i18n, { LANGUAGE_KEY } from "../../../i18n";
import api from "../../../lib/api";
import { queryKeys } from "../../../lib/queryKeys";
import { createTestQueryClient, logInAs } from "../../../test/utils";
import type { ProfileType } from "../utils/User";
import { useChangeLanguage, useProfileLanguage } from "./useProfileLanguage";

vi.mock("../../../lib/api", () => {
    const api = { get: vi.fn(), post: vi.fn(), put: vi.fn(), patch: vi.fn(), delete: vi.fn() };
    return { default: api, api, getRequest: vi.fn() };
});

/** The profile of user 7, as loaded, with the language saved on it. */
function setup(account?: object) {
    const client = createTestQueryClient();
    if (account) client.setQueryData(queryKeys.fullProfile(7), { id: 7, account } as unknown as ProfileType);
    const wrapper = ({ children }: { children: ReactNode }) => (
        <QueryClientProvider client={client}>{children}</QueryClientProvider>
    );
    const savedLanguage = () => client.getQueryData<ProfileType>(queryKeys.fullProfile(7))?.account?.language;
    return { wrapper, savedLanguage, client };
}

// setup.ts switches back to English after each test.
describe("useProfileLanguage", () => {
    beforeEach(() => {
        vi.clearAllMocks();
        (api.patch as Mock).mockResolvedValue({ data: {} });
    });

    it("shows the language saved on the profile and remembers it in the browser", async () => {
        const { wrapper } = setup({ onboarded: true, language: "de" });
        renderHook(() => useProfileLanguage(7), { wrapper });
        await waitFor(() => expect(i18n.language).toBe("de"));
        expect(localStorage.getItem(LANGUAGE_KEY)).toBe("de");
        expect(document.documentElement).toHaveAttribute("lang", "de");
        expect(api.patch).not.toHaveBeenCalled();
    });

    it("leaves the language alone when it is the one saved", () => {
        const { wrapper } = setup({ onboarded: true, language: "en" });
        renderHook(() => useProfileLanguage(7), { wrapper });
        expect(i18n.language).toBe("en");
        expect(localStorage.getItem(LANGUAGE_KEY)).toBeNull();
        expect(api.patch).not.toHaveBeenCalled();
    });

    it("saves the language shown on a profile without a supported one", () => {
        const { wrapper, savedLanguage } = setup({ onboarded: true, language: "it" });
        renderHook(() => useProfileLanguage(7), { wrapper });
        expect(api.patch).toHaveBeenCalledWith("/api/user/7/", { account: { language: "en" } });
        expect(savedLanguage()).toBe("en");
        expect(i18n.language).toBe("en");
    });

    it("does not switch back when a later profile still has the old language", async () => {
        const { wrapper, client } = setup({ onboarded: true, language: "en" });
        renderHook(() => useProfileLanguage(7), { wrapper });
        await act(() => i18n.changeLanguage("de"));
        // The answer to a request sent before the language was saved.
        act(() => {
            client.setQueryData(queryKeys.fullProfile(7), {
                id: 7,
                account: { language: "en" },
            } as unknown as ProfileType);
        });
        expect(i18n.language).toBe("de");
    });

    it("waits for the profile", () => {
        const { wrapper } = setup();
        renderHook(() => useProfileLanguage(7), { wrapper });
        expect(api.patch).not.toHaveBeenCalled();
        expect(i18n.language).toBe("en");
    });
});

describe("useChangeLanguage", () => {
    beforeEach(() => {
        vi.clearAllMocks();
        (api.patch as Mock).mockResolvedValue({ data: {} });
    });

    it("shows the language and saves it on the profile of the user logged in", async () => {
        logInAs(7);
        const { wrapper, savedLanguage } = setup({ onboarded: true, language: "en" });
        const { result } = renderHook(() => useChangeLanguage(), { wrapper });
        await act(async () => result.current("fr"));
        expect(i18n.language).toBe("fr");
        expect(api.patch).toHaveBeenCalledWith("/api/user/7/", { account: { language: "fr" } });
        expect(savedLanguage()).toBe("fr");
    });

    it("only shows the language when nobody is logged in", async () => {
        const { wrapper } = setup();
        const { result } = renderHook(() => useChangeLanguage(), { wrapper });
        await act(async () => result.current("de"));
        expect(i18n.language).toBe("de");
        expect(localStorage.getItem(LANGUAGE_KEY)).toBe("de");
        expect(api.patch).not.toHaveBeenCalled();
    });
});
