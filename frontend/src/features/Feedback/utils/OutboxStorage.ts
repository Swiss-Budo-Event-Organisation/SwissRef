/** Where the unsent feedback is kept; apart from Outbox.ts, so that logging out does not need the API. */
import { getUser } from "../../../lib/auth";
import { FEEDBACK_OUTBOX } from "../../../lib/constants";

export const feedbackStorageKey = () => `${FEEDBACK_OUTBOX}.${getUser()}`;

/** Removes the logged-in user's unsent feedback, on logout. */
export function clearFeedback() {
    localStorage.removeItem(feedbackStorageKey());
}
