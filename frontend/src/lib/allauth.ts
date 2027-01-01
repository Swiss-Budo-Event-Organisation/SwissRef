/**
 * django-allauth's headless "app" client: login, second factors,
 * reauthentication and managing the factors.
 *
 * During login allauth identifies the attempt by a session token, sent back
 * as X-Session-Token. Once the user is fully authenticated the response
 * carries the access token, which lib/auth.ts keeps, and sets the refresh
 * token as an HttpOnly cookie. Further calls authenticate with the access
 * token.
 *
 * Every function resolves with allauth's response body, also for 4xx
 * answers: a 401 is how allauth asks for the next step (see pendingFlow
 * and needsReauthentication).
 */
import { clearFeedback } from "../features/Feedback/utils/OutboxStorage";
import axios from "axios";
import i18n, { currentLanguage } from "../i18n";
import { ALLAUTH_URL, clearTokens, setTokens, validToken } from "./auth";
import type { GuardFields } from "./guard";
import { getCredential, type JSONOptions } from "./webauthn";

export type Flow = { id: string; is_pending?: boolean; types?: string[] };

export type AllauthError = { message: string; code: string; param?: string };

/**
 * The data of a response: its shape depends on the endpoint, and with a
 * 401 allauth lists the flows, the steps it waits for.
 */
type Data<T> = T & { flows?: Flow[] };

/** The WebAuthn options allauth sends before a passkey is used or added. */
type RequestOptions = { request_options: JSONOptions };
type CreationOptions = { creation_options: JSONOptions };

export type AllauthResponse<T = unknown> = {
    status: number;
    data?: Data<T>;
    meta?: {
        is_authenticated?: boolean;
        session_token?: string;
        access_token?: string;
        /** When the refresh token in the cookie expires, in seconds since the epoch. */
        refresh_token_expires_at?: number;
        [key: string]: unknown;
    };
    errors?: AllauthError[];
};

export type Authenticator = {
    id?: number;
    type: "totp" | "recovery_codes" | "webauthn";
    name?: string;
    is_passwordless?: boolean;
    created_at: number;
    last_used_at: number | null;
    total_code_count?: number;
    unused_code_count?: number;
    unused_codes?: string[];
};

// With credentials, so that the browser keeps the refresh token cookie and
// sends it back to delete it on logout, also from another origin.
const client = axios.create({ baseURL: ALLAUTH_URL, validateStatus: () => true, withCredentials: true });

let sessionToken: string | null = null;

type Options = { authenticated?: boolean };

async function call<T = unknown>(
    method: "get" | "post" | "put" | "delete",
    path: string,
    data?: unknown,
    { authenticated = true }: Options = {},
): Promise<AllauthResponse<T>> {
    // allauth's messages come in the language shown, not the browser's.
    const headers: Record<string, string> = { "Accept-Language": currentLanguage() };
    if (authenticated) {
        const token = await validToken();
        if (token) headers.Authorization = `Bearer ${token}`;
    }
    if (sessionToken) headers["X-Session-Token"] = sessionToken;
    const res = await client.request({ method, url: path, data, headers });
    const body: AllauthResponse<T> = res.data && typeof res.data === "object" ? res.data : { status: res.status };
    const meta = body.meta;
    if (meta?.access_token) {
        setTokens(meta.access_token, meta.refresh_token_expires_at);
        sessionToken = null;
    } else if (meta?.session_token) {
        sessionToken = meta.session_token;
    }
    return body;
}

/** The step allauth waits for, e.g. "mfa_authenticate". */
export function pendingFlow(res: AllauthResponse): Flow | undefined {
    return res.data?.flows?.find((flow) => flow.is_pending);
}

/** The ways to confirm a sensitive change, when allauth asks for one. */
export function needsReauthentication(res: AllauthResponse): Flow[] | null {
    if (res.status !== 401 || !res.meta?.is_authenticated) return null;
    const flows = (res.data?.flows ?? []).filter((flow) => ["reauthenticate", "mfa_reauthenticate"].includes(flow.id));
    return flows.length ? flows : null;
}

export function isLoggedIn(res: AllauthResponse): boolean {
    return res.status === 200 && Boolean(res.meta?.access_token);
}

export function errorMessage(res: AllauthResponse, fallback = i18n.t("errors.generic")): string {
    return res.errors?.map((error) => error.message).join(" ") || fallback;
}

/** The options to use a passkey with; without them it fails like any other error. */
function requestOptions(res: AllauthResponse<RequestOptions>): JSONOptions {
    const options = res.data?.request_options;
    if (!options) throw new Error(errorMessage(res));
    return options;
}

/** The options to add a passkey or security key with, from getWebAuthnCreationOptions. */
export function creationOptions(res: AllauthResponse<CreationOptions>): JSONOptions {
    const options = res.data?.creation_options;
    if (!options) throw new Error(errorMessage(res));
    return options;
}

// Login -----------------------------------------------------------------------

/**
 * Login with username and password. The guard fields (see lib/guard) are
 * sent along; after failed attempts the answer's meta.challenge_required
 * asks for a solved challenge with the next one.
 */
export async function login(username: string, password: string, guard?: GuardFields) {
    sessionToken = null;
    clearTokens();
    return call("post", "/auth/login", { username, password, ...guard }, { authenticated: false });
}

/** Whether the next login needs a solved challenge. */
export function challengeRequired(res: AllauthResponse): boolean {
    return Boolean(res.meta?.challenge_required) || hasError(res, "challenge_required");
}

export function hasError(res: AllauthResponse, code: string): boolean {
    return Boolean(res.errors?.some((error) => error.code === code));
}

/** The second factor: an authenticator app code or a recovery code. */
export async function mfaAuthenticate(code: string) {
    return call("post", "/auth/2fa/authenticate", { code }, { authenticated: false });
}

/** The second factor with a passkey or security key. */
export async function mfaAuthenticateWebAuthn() {
    const options = await call<RequestOptions>("get", "/auth/webauthn/authenticate", undefined, {
        authenticated: false,
    });
    const credential = await getCredential(requestOptions(options));
    return call("post", "/auth/webauthn/authenticate", { credential }, { authenticated: false });
}

/**
 * Log in with a passkey alone. With mediation "conditional" the browser
 * offers the passkeys in the username field's autofill.
 */
export async function passkeyLogin(extra: { mediation?: CredentialMediationRequirement; signal?: AbortSignal } = {}) {
    sessionToken = null;
    const options = await call<RequestOptions>("get", "/auth/webauthn/login", undefined, { authenticated: false });
    const credential = await getCredential(requestOptions(options), extra);
    return call("post", "/auth/webauthn/login", { credential }, { authenticated: false });
}

/** Ends the session on the server, which revokes the tokens. */
export async function logout() {
    try {
        await call("delete", "/auth/session");
    } finally {
        sessionToken = null;
        clearFeedback();
        clearTokens();
    }
}

// Reauthentication --------------------------------------------------------------

export async function reauthenticate(password: string) {
    return call("post", "/auth/reauthenticate", { password });
}

export async function mfaReauthenticate(code: string) {
    return call("post", "/auth/2fa/reauthenticate", { code });
}

export async function webauthnReauthenticate() {
    const options = await call<RequestOptions>("get", "/auth/webauthn/reauthenticate");
    const credential = await getCredential(requestOptions(options));
    return call("post", "/auth/webauthn/reauthenticate", { credential });
}

// Password ------------------------------------------------------------------------

/**
 * Logs out every other device. This one stays logged in: the response
 * carries new tokens, which call() keeps.
 */
export async function changePassword(currentPassword: string, newPassword: string) {
    return call("post", "/account/password/change", {
        current_password: currentPassword,
        new_password: newPassword,
    });
}

// Sessions ------------------------------------------------------------------------

/** A browser or device where the user is logged in (allauth.usersessions). */
export type UserSession = {
    id: number;
    /** The address and browser of the login; 0.0.0.0 and empty for logins from before the list. */
    ip: string;
    user_agent: string;
    created_at: number;
    /** When it last got a new refresh token, i.e. was last used, within a few minutes. */
    last_seen_at: number;
    is_current: boolean;
};

export async function getSessions() {
    return call<UserSession[]>("get", "/auth/sessions");
}

/** Logs out the given sessions; answers with the ones left. */
export async function endSessions(ids: number[]) {
    return call<UserSession[]>("delete", "/auth/sessions", { sessions: ids });
}

/**
 * Logs out every other device and browser. This one stays logged in, with
 * new tokens in the response, which call() keeps.
 */
export async function endOtherSessions() {
    return call("delete", "/auth/sessions/others");
}

// Managing the factors ------------------------------------------------------------

export async function getAuthenticators() {
    return call<Authenticator[]>("get", "/account/authenticators");
}

/** 404 with meta.secret and meta.totp_url while no app is set up. */
export async function getTOTP() {
    return call<Authenticator>("get", "/account/authenticators/totp");
}

export async function activateTOTP(code: string) {
    return call<Authenticator>("post", "/account/authenticators/totp", { code });
}

export async function deactivateTOTP() {
    return call("delete", "/account/authenticators/totp");
}

export async function getRecoveryCodes() {
    return call<Authenticator>("get", "/account/authenticators/recovery-codes");
}

export async function regenerateRecoveryCodes() {
    return call<Authenticator>("post", "/account/authenticators/recovery-codes");
}

export async function getWebAuthnCreationOptions(passwordless: boolean) {
    const query = passwordless ? "?passwordless" : "";
    return call<CreationOptions>("get", `/account/authenticators/webauthn${query}`);
}

export async function addWebAuthn(name: string, credential: unknown) {
    return call<Authenticator>("post", "/account/authenticators/webauthn", { name, credential });
}

export async function renameWebAuthn(id: number, name: string) {
    return call<Authenticator>("put", "/account/authenticators/webauthn", { id, name });
}

export async function deleteWebAuthn(ids: number[]) {
    return call("delete", "/account/authenticators/webauthn", { authenticators: ids });
}

// Password reset --------------------------------------------------------------

/** Sends a link to reset the password to the address, if an account uses it. */
export async function requestPasswordReset(email: string) {
    return call("post", "/auth/password/request", { email }, { authenticated: false });
}

/**
 * Sets a new password with the key from the link. Succeeds with a 401,
 * since the user is not logged in afterwards.
 */
export async function resetPassword(key: string, password: string) {
    return call("post", "/auth/password/reset", { key, password }, { authenticated: false });
}
