import { QueryClient } from "@tanstack/react-query";
import { httpStatus } from "./errors";

const MINUTE = 1000 * 60;

/**
 * How long loaded data counts as fresh, and how long it is kept once no
 * page shows it. Most data, such as the events and the lookups of the
 * forms, changes rarely.
 */
export const QUERY_DEFAULTS = { staleTime: 10 * MINUTE, gcTime: 30 * MINUTE };

/** react-query's own defaults: loaded again whenever a page shows it, e.g. lists others change. */
export const REFETCH_ON_MOUNT = { staleTime: 0, gcTime: 5 * MINUTE };

/** Loaded again whenever shown, and forgotten at once: forms start from what is saved now. */
export const ALWAYS_FRESH = { staleTime: 0, gcTime: 0 };

/** Changes now and then, such as the user's own applications. */
export const SHORT_LIVED = { staleTime: 2 * MINUTE, gcTime: 10 * MINUTE };

/** react-query's own default: three retries. */
const MAX_RETRIES = 3;

/**
 * Whether a failed query is tried again. A refusal by the server (401, 403, 404 and the like)
 * would be the same again, so the page shows it at once instead of after the back-off; network
 * errors and server errors (5xx) get the usual retries.
 */
export function shouldRetry(failureCount: number, error: unknown): boolean {
    const status = httpStatus(error);
    if (status !== undefined && status >= 400 && status < 500) return false;
    return failureCount < MAX_RETRIES;
}

export function createQueryClient() {
    return new QueryClient({ defaultOptions: { queries: { ...QUERY_DEFAULTS, retry: shouldRetry } } });
}
