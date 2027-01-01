/**
 * Key in localStorage of who is logged in and until when, see lib/auth.ts.
 * The tokens themselves are not in web storage.
 */
export const SESSION = "session";

/**
 * Key of the refresh token in sessionStorage, where logins from before the
 * HttpOnly cookie kept it. The next refresh moves it into the cookie.
 */
export const LEGACY_REFRESH_TOKEN = "refresh";

/** Key in localStorage of the contest feedback not yet sent, followed by the user id. */
export const FEEDBACK_OUTBOX = "contestFeedback";
