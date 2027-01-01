import axios, { AxiosError, AxiosResponse, InternalAxiosRequestConfig } from "axios";
import { afterEach, describe, expect, it, vi } from "vitest";
import i18n from "../i18n";
import { makeToken } from "../test/utils";
import api, { getRequest } from "./api";
import { getUser, setTokens } from "./auth";
import { SESSION } from "./constants";

const now = () => Math.floor(Date.now() / 1000);

/** Logged in as user 7, as after a reload: the session is noted, the token may be old. */
function logIn(access = makeToken(7)) {
    setTokens(access, now() + 86400);
    localStorage.setItem(SESSION, JSON.stringify({ user: 7, expires: now() + 86400 }));
}

/** allauth hands out a new access token for the refresh token cookie. */
function refreshTo(access: string) {
    return vi.spyOn(axios, "post").mockResolvedValue({
        status: 200,
        data: { status: 200, data: { access_token: access, refresh_token_expires_at: now() + 86400 } },
    });
}

/** Answers with the given statuses in turn and remembers the Authorization headers. */
function answerWith(...statuses: number[]) {
    const sent: unknown[] = [];
    api.defaults.adapter = async (config: InternalAxiosRequestConfig) => {
        sent.push(config.headers.Authorization);
        const status = statuses.shift() ?? 200;
        const response = { data: { status }, status, statusText: "", headers: {}, config };
        if (status >= 400) {
            throw Object.assign(new Error(`HTTP ${status}`), { isAxiosError: true, config, response });
        }
        return response;
    };
    return sent;
}

/** Answers every request without the network and remembers its headers. */
function captureHeaders() {
    const sent: Record<string, unknown>[] = [];
    api.defaults.adapter = async (config: InternalAxiosRequestConfig) => {
        sent.push({ ...config.headers });
        return { data: {}, status: 200, statusText: "OK", headers: {}, config };
    };
    return sent;
}

describe("api", () => {
    const adapter = api.defaults.adapter;
    afterEach(() => {
        api.defaults.adapter = adapter;
    });

    it("asks the backend for the language shown", async () => {
        const sent = captureHeaders();
        await api.get("/api/events/");
        await i18n.changeLanguage("fr");
        await api.get("/api/licenses/");

        expect(sent.map((headers) => headers["Accept-Language"])).toEqual(["en", "fr"]);
    });

    it("sends concurrent saves to the same address without cancelling one", async () => {
        const bodies: unknown[] = [];
        api.defaults.adapter = async (config: InternalAxiosRequestConfig) => {
            // Both requests are under way before either is answered.
            await new Promise((resolve) => setTimeout(resolve, 10));
            if (config.signal?.aborted) throw new Error("aborted");
            bodies.push(JSON.parse(config.data));
            return { data: {}, status: 200, statusText: "OK", headers: {}, config };
        };

        const results = await Promise.allSettled([
            api.patch("/api/user/1/", { language: "de" }),
            api.patch("/api/user/1/", { theme: "dark" }),
        ]);

        expect(results.map((result) => result.status)).toEqual(["fulfilled", "fulfilled"]);
        expect(bodies).toEqual([{ language: "de" }, { theme: "dark" }]);
    });

    it("passes on the caller's signal, so react-query can cancel a query", async () => {
        let received: unknown;
        api.defaults.adapter = async (config: InternalAxiosRequestConfig) => {
            received = config.signal;
            return { data: {}, status: 200, statusText: "OK", headers: {}, config };
        };
        const controller = new AbortController();

        await api.get("/api/events/", { signal: controller.signal });

        expect(received).toBe(controller.signal);
    });

    it("sends the access token", async () => {
        const access = makeToken(7);
        logIn(access);
        const sent = answerWith(200);

        await api.get("/api/events/");

        expect(sent).toEqual([`Bearer ${access}`]);
    });

    it("sends no token when logged out", async () => {
        const sent = answerWith(200);

        await api.get("/api/events/");

        expect(sent).toEqual([undefined]);
    });

    it("tries once more with a new token when the server rejects the old one", async () => {
        const old = makeToken(7);
        const fresh = makeToken(7, 600);
        logIn(old);
        const post = refreshTo(fresh);
        const sent = answerWith(401, 200);

        const response = await api.get("/api/events/");

        expect(response.status).toBe(200);
        expect(post).toHaveBeenCalledTimes(1);
        expect(sent).toEqual([`Bearer ${old}`, `Bearer ${fresh}`]);
    });

    it("tries only once, so a rejected new token fails the request", async () => {
        logIn();
        refreshTo(makeToken(7, 600));
        const sent = answerWith(401, 401, 200);

        await expect(api.get("/api/events/")).rejects.toMatchObject({ response: { status: 401 } });
        expect(sent).toHaveLength(2);
    });

    it("fails without a second try when the session has ended", async () => {
        logIn();
        const rejected = new AxiosError("", "", undefined, undefined, { status: 401 } as AxiosResponse);
        vi.spyOn(axios, "post").mockRejectedValue(rejected);
        const sent = answerWith(401, 200);

        await expect(api.get("/api/events/")).rejects.toMatchObject({ response: { status: 401 } });
        expect(sent).toHaveLength(1);
        expect(getUser()).toBeUndefined();
    });

    it("does not refresh the token for other errors", async () => {
        logIn();
        const post = refreshTo(makeToken(7, 600));
        answerWith(403);

        await expect(api.get("/api/events/")).rejects.toMatchObject({ response: { status: 403 } });
        expect(post).not.toHaveBeenCalled();
    });

    it("getRequest answers with the data and passes the signal on", async () => {
        let received: unknown;
        api.defaults.adapter = async (config: InternalAxiosRequestConfig) => {
            received = config.signal;
            return { data: [{ id: 1 }], status: 200, statusText: "OK", headers: {}, config };
        };
        const controller = new AbortController();

        expect(await getRequest("/api/licenses/", controller.signal)).toEqual([{ id: 1 }]);
        expect(received).toBe(controller.signal);
    });
});
