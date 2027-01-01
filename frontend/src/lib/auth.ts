/**
 * The JWTs django-allauth hands out once a user is fully logged in, i.e.
 * after the second factor.
 *
 * The access token (5 minutes) lives in memory only. The refresh token
 * (30 days, rotated on every use) is kept by the browser in an HttpOnly
 * cookie that scripts can't read (see the backend's accounts.refresh_cookie).
 * So the login survives closing the app, and all tabs share it. Which user
 * is logged in and until when is noted in localStorage, so that the app
 * knows it at once after a reload.
 */
import { httpStatus } from "./errors";
import axios from "axios";
import { jwtDecode } from "jwt-decode";
import { LEGACY_REFRESH_TOKEN, SESSION } from "./constants";

export const ALLAUTH_URL = `${import.meta.env.VITE_API_URL ?? ""}/_allauth/app/v1`;

/** Seconds before expiry at which an access token is refreshed. */
const EXPIRY_MARGIN = 30;

/** Refreshes from all tabs take turns: the cookie's token is rotated each time. */
const REFRESH_LOCK = "refresh-token";

/** Sent with each refresh; the backend requires it against CSRF. */
const REFRESH_HEADERS = { "X-Requested-With": "XMLHttpRequest" };

let accessToken: string | null = null;
let refreshing: Promise<string | null> | null = null;

type Claims = { sub?: string; exp?: number };

/** Who is logged in, and when the refresh token expires (seconds since the epoch). */
type Session = { user: number; expires: number };

function decode(token: string): Claims | null {
    try {
        return jwtDecode<Claims>(token);
    } catch {
        return null;
    }
}

function expiresWithin(token: string, seconds: number): boolean {
    const exp = decode(token)?.exp;
    return exp === undefined || exp - seconds < Date.now() / 1000;
}

function parseSession(value: string | null): Session | null {
    try {
        const session = value ? JSON.parse(value) : null;
        return typeof session?.user === "number" && typeof session?.expires === "number" ? session : null;
    } catch {
        return null;
    }
}

function readSession(): Session | null {
    const session = parseSession(localStorage.getItem(SESSION));
    return session && session.expires > Date.now() / 1000 ? session : null;
}

/**
 * Logins from before the cookie kept the refresh token in sessionStorage.
 * Until the next refresh moves it into the cookie, the session is noted
 * from it.
 */
function adoptLegacyToken() {
    const legacy = sessionStorage.getItem(LEGACY_REFRESH_TOKEN);
    if (!legacy || readSession()) return;
    const { sub, exp } = decode(legacy) ?? {};
    if (sub && exp) localStorage.setItem(SESSION, JSON.stringify({ user: Number(sub), expires: exp }));
}

/**
 * Notes the access token, and the expiry of the refresh token that came with
 * it. Without one the refresh token was not rotated and keeps its expiry.
 */
export function setTokens(access: string, refreshExpiresAt?: number | null) {
    accessToken = access;
    const { sub, exp } = decode(access) ?? {};
    if (!sub) return;
    const expires = refreshExpiresAt ?? readSession()?.expires ?? exp ?? 0;
    localStorage.setItem(SESSION, JSON.stringify({ user: Number(sub), expires }));
}

export function clearTokens() {
    accessToken = null;
    refreshing = null;
    localStorage.removeItem(SESSION);
    sessionStorage.removeItem(LEGACY_REFRESH_TOKEN);
}

/**
 * The id of the logged-in user, from the given token, the access token or
 * else the noted session. undefined when nobody is logged in.
 */
export function getUser(tk: string | null = null): number | undefined {
    if (tk) {
        const sub = decode(tk)?.sub;
        return sub ? Number(sub) : undefined;
    }
    if (accessToken && !expiresWithin(accessToken, 0)) return getUser(accessToken);
    return readSession()?.user;
}

/** Runs fn while no other tab refreshes. */
function withRefreshLock<T>(fn: () => Promise<T>): Promise<T> {
    return navigator.locks ? navigator.locks.request(REFRESH_LOCK, fn) : fn();
}

async function exchangeRefreshToken(): Promise<string | null> {
    if (!readSession()) return null;
    try {
        const res = await withRefreshLock(() => {
            // Read inside the lock: another tab may have moved it already.
            const legacy = sessionStorage.getItem(LEGACY_REFRESH_TOKEN);
            return axios.post(`${ALLAUTH_URL}/tokens/refresh`, legacy ? { refresh_token: legacy } : {}, {
                withCredentials: true,
                headers: REFRESH_HEADERS,
            });
        });
        sessionStorage.removeItem(LEGACY_REFRESH_TOKEN);
        setTokens(res.data.data.access_token, res.data.data.refresh_token_expires_at);
        return accessToken;
    } catch (error) {
        // Refused: expired, used up or revoked by a logout. Without an answer
        // or while the server is busy or broken, the login is kept.
        const status = httpStatus(error);
        if (status !== undefined && status < 500 && status !== 429) clearTokens();
        return null;
    }
}

/**
 * Get a new access token. Parallel callers share one request: refresh
 * tokens are rotated, so a second request with the same one would fail.
 */
export function refreshToken(): Promise<string | null> {
    if (!refreshing) {
        const pending = exchangeRefreshToken();
        refreshing = pending;
        pending.finally(() => {
            if (refreshing === pending) refreshing = null;
        });
    }
    return refreshing;
}

/** A current access token, refreshed when needed; null when logged out. */
export async function validToken(): Promise<string | null> {
    if (accessToken && !expiresWithin(accessToken, EXPIRY_MARGIN)) {
        return accessToken;
    }
    return refreshToken();
}

/**
 * When another tab logs in as someone else or logs out, this one reloads,
 * so it shows the same user as the cookie it shares.
 */
function followOtherTabs(event: StorageEvent) {
    if (event.storageArea !== localStorage || (event.key !== SESSION && event.key !== null)) return;
    const shown = accessToken ? getUser(accessToken) : parseSession(event.oldValue)?.user;
    if (parseSession(event.newValue)?.user !== shown) window.location.reload();
}

adoptLegacyToken();
window.addEventListener("storage", followOtherTabs);
