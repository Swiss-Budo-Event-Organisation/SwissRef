/**
 * The feedback not yet saved on the server. An entry is kept in the browser
 * until the server has it, so nothing is lost on a bad network in the hall.
 * Each user has their own, which is removed when they log out. The server
 * knows an entry by its client_id, so sending one twice does not add two.
 */
import api from "../../../lib/api";
import { errorMessages, httpStatus } from "../../../lib/errors";
import { feedbackStorageKey } from "./OutboxStorage";
import type { FeedbackInput } from "./Feedback";

export type Pending = {
    input: FeedbackInput;
    /** The referee's name, to tell the entries apart. */
    referee: string;
    /** Why the server refused it; such an entry is not sent again. */
    error?: string;
};

const listeners = new Set<() => void>();
const NONE: Pending[] = [];
/** How long to wait for the server before the entry is tried again later. */
const TIMEOUT = 20_000;
let cache: { text: string | null; entries: Pending[] } = { text: null, entries: NONE };

/** The entries of the logged-in user, the oldest first; the same array while they don't change. */
export function pendingFeedback(): Pending[] {
    const text = localStorage.getItem(feedbackStorageKey());
    if (text !== cache.text) {
        let entries = NONE;
        try {
            if (text) entries = JSON.parse(text) as Pending[];
        } catch {
            // Not written by this page: ignore it.
        }
        cache = { text, entries };
    }
    return cache.entries;
}

function keep(key: string, change: (entries: Pending[]) => Pending[]) {
    let entries: Pending[] = [];
    try {
        entries = JSON.parse(localStorage.getItem(key) ?? "[]") as Pending[];
    } catch {
        // Not written by this page: replace it.
    }
    const next = change(entries);
    if (next.length === 0) localStorage.removeItem(key);
    else localStorage.setItem(key, JSON.stringify(next));
    listeners.forEach((listener) => listener());
}

/** Calls the listener when the entries change, also in another tab. */
export function subscribeFeedback(listener: () => void) {
    listeners.add(listener);
    window.addEventListener("storage", listener);
    return () => {
        listeners.delete(listener);
        window.removeEventListener("storage", listener);
    };
}

export function queueFeedback(entry: Pending) {
    keep(feedbackStorageKey(), (entries) => [...entries, entry]);
}

export function discardFeedback(clientId: string) {
    keep(feedbackStorageKey(), (entries) => entries.filter((entry) => entry.input.client_id !== clientId));
}

let sending: Promise<void> | null = null;

async function send() {
    const key = feedbackStorageKey();
    for (;;) {
        // Read anew each time, as entries may be added while one is sent.
        const next = key === feedbackStorageKey() && pendingFeedback().find((entry) => !entry.error);
        if (!next) return;
        const id = next.input.client_id;
        try {
            await api.post("/api/feedback/", next.input, { timeout: TIMEOUT });
        } catch (error) {
            const status = httpStatus(error);
            // No answer, a busy or broken server or no login: try again later.
            if (status === undefined || status >= 500 || status === 401 || status === 429) return;
            const message = errorMessages(error, String(status)).join(" ");
            keep(key, (entries) =>
                entries.map((entry) => (entry.input.client_id === id ? { ...entry, error: message } : entry)),
            );
            continue;
        }
        keep(key, (entries) => entries.filter((entry) => entry.input.client_id !== id));
    }
}

/** Sends the waiting entries, one after the other; calls while sending share the run. */
export function sendFeedback(): Promise<void> {
    sending ??= send().finally(() => {
        sending = null;
    });
    return sending;
}
