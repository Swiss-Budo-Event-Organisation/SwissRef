import axios, { AxiosError } from "axios";
import { afterEach, describe, expect, it, vi } from "vitest";
import { clearTokens, getUser, setTokens, validToken } from "./auth";
import { LEGACY_REFRESH_TOKEN, SESSION } from "./constants";
import { makeToken } from "../test/utils";

const REFRESH_URL = expect.stringMatching(/\/_allauth\/app\/v1\/tokens\/refresh$/);
const REFRESH_OPTIONS = { withCredentials: true, headers: { "X-Requested-With": "XMLHttpRequest" } };

const now = () => Math.floor(Date.now() / 1000);

/** allauth's answer; without an expiry the refresh token was not rotated. */
function refreshed(access: string, expires: number | null = now() + 86400) {
    return {
        status: 200,
        data: { status: 200, data: { access_token: access, refresh_token_expires_at: expires } },
    };
}

function noteSession(user: number, expires = now() + 86400) {
    localStorage.setItem(SESSION, JSON.stringify({ user, expires }));
}

describe("auth", () => {
    afterEach(() => {
        vi.unstubAllGlobals();
    });

    it("reads the user id from a token", () => {
        expect(getUser(makeToken(7))).toBe(7);
        expect(getUser()).toBeUndefined();
        setTokens(makeToken(9), now() + 86400);
        expect(getUser()).toBe(9);
    });

    it("knows the user from the noted session after a reload", () => {
        noteSession(9);
        expect(getUser()).toBe(9);
    });

    it("forgets the user once the refresh token has expired", () => {
        noteSession(9, now() - 10);
        expect(getUser()).toBeUndefined();
    });

    it("keeps the tokens out of web storage", () => {
        const access = makeToken(7);
        const expires = now() + 86400;
        setTokens(access, expires);
        expect(JSON.stringify({ ...localStorage, ...sessionStorage })).not.toContain(access);
        expect(JSON.parse(localStorage.getItem(SESSION)!)).toEqual({ user: 7, expires });
    });

    it("returns a valid access token", async () => {
        const token = makeToken(7);
        setTokens(token);
        expect(await validToken()).toBe(token);
    });

    it("refreshes a token about to expire with the cookie", async () => {
        setTokens(makeToken(7, 10), now() + 100);
        const fresh = makeToken(7);
        const expires = now() + 86400;
        const post = vi.spyOn(axios, "post").mockResolvedValue(refreshed(fresh, expires));
        expect(await validToken()).toBe(fresh);
        expect(post).toHaveBeenCalledWith(REFRESH_URL, {}, REFRESH_OPTIONS);
        expect(JSON.parse(localStorage.getItem(SESSION)!)).toEqual({ user: 7, expires });
    });

    it("keeps the expiry when the refresh token was not rotated", async () => {
        const expires = now() + 100;
        setTokens(makeToken(7, 10), expires);
        vi.spyOn(axios, "post").mockResolvedValue(refreshed(makeToken(7), null));
        await validToken();
        expect(JSON.parse(localStorage.getItem(SESSION)!).expires).toBe(expires);
    });

    it("refreshes only once for parallel requests", async () => {
        noteSession(7);
        const fresh = makeToken(7);
        const post = vi.spyOn(axios, "post").mockResolvedValue(refreshed(fresh));
        const tokens = await Promise.all([validToken(), validToken(), validToken()]);
        expect(tokens).toEqual([fresh, fresh, fresh]);
        expect(post).toHaveBeenCalledTimes(1);
    });

    it("takes turns with other tabs", async () => {
        noteSession(7);
        const request = vi.fn((_name: string, fn: () => Promise<unknown>) => fn());
        vi.stubGlobal("navigator", { ...navigator, locks: { request } });
        vi.spyOn(axios, "post").mockResolvedValue(refreshed(makeToken(7)));
        await validToken();
        expect(request).toHaveBeenCalledWith("refresh-token", expect.any(Function));
    });

    it("moves a refresh token from before the cookie into it", async () => {
        sessionStorage.setItem(LEGACY_REFRESH_TOKEN, "legacy");
        noteSession(7);
        const post = vi.spyOn(axios, "post").mockResolvedValue(refreshed(makeToken(7)));
        await validToken();
        expect(post).toHaveBeenCalledWith(REFRESH_URL, { refresh_token: "legacy" }, REFRESH_OPTIONS);
        expect(sessionStorage.getItem(LEGACY_REFRESH_TOKEN)).toBeNull();
    });

    it("stays logged in while the server cannot be reached", async () => {
        noteSession(7);
        vi.spyOn(axios, "post").mockRejectedValue(new AxiosError("Network Error"));
        expect(await validToken()).toBeNull();
        expect(getUser()).toBe(7);
    });

    it("logs out when the refresh token is rejected", async () => {
        noteSession(7);
        vi.spyOn(axios, "post").mockRejectedValue(
            new AxiosError("", "", undefined, undefined, { status: 401 } as never),
        );
        expect(await validToken()).toBeNull();
        expect(localStorage.getItem(SESSION)).toBeNull();
        expect(getUser()).toBeUndefined();
    });

    it("returns null without anybody logged in", async () => {
        const post = vi.spyOn(axios, "post");
        clearTokens();
        expect(await validToken()).toBeNull();
        expect(post).not.toHaveBeenCalled();
    });
});

describe("tabs", () => {
    function otherTab(oldValue: string | null, newValue: string | null) {
        window.dispatchEvent(
            new StorageEvent("storage", { key: SESSION, oldValue, newValue, storageArea: localStorage }),
        );
    }

    const session = (user: number) => JSON.stringify({ user, expires: now() + 86400 });

    it("reloads when another tab logs in as someone else or logs out", () => {
        const reload = vi.fn();
        vi.stubGlobal("location", { ...window.location, reload });
        setTokens(makeToken(7));
        otherTab(session(7), session(7));
        expect(reload).not.toHaveBeenCalled();
        otherTab(session(7), session(8));
        expect(reload).toHaveBeenCalledTimes(1);
        otherTab(session(7), null);
        expect(reload).toHaveBeenCalledTimes(2);
        vi.unstubAllGlobals();
    });

    it("reloads when another tab logs in", () => {
        const reload = vi.fn();
        vi.stubGlobal("location", { ...window.location, reload });
        otherTab(null, session(7));
        expect(reload).toHaveBeenCalledTimes(1);
        vi.unstubAllGlobals();
    });
});
