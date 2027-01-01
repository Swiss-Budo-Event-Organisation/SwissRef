import type { TFunction } from "i18next";
import api, { getRequest } from "../../../lib/api";

/**
 * The criteria of the contest feedback, in the order of the form. Each is
 * rated from 0 to twice the number of its named positions minus two, with a
 * half step between two names (see ContestFeedback.RATINGS in the backend).
 * `ideal` is the index of the best position.
 */
export const CRITERIA = [
    { name: "score", positions: ["wrongPerson", "wrongScore", "rightHesitant", "right"], ideal: 3 },
    { name: "penalty", positions: ["tooEarly", "justRight", "tooLate"], ideal: 1 },
    { name: "positioning", positions: ["tooClose", "justRight", "tooFar"], ideal: 1 },
    { name: "voice", positions: ["tooHesitant", "justRight", "tooForceful"], ideal: 1 },
    { name: "gestures", positions: ["hesitant", "unclear", "goodGestures", "heldTooLong"], ideal: 2 },
    { name: "teamwork", positions: ["noCommunication", "takesInput", "twoWay"], ideal: 2 },
    { name: "overall", positions: ["notGood", "ok", "good", "exceptional"], ideal: 3 },
] as const;

export type Criterion = (typeof CRITERIA)[number];

export type Ratings = Partial<Record<Criterion["name"], number>>;

/** An entry as the form sends it; `client_id` makes sending it again safe. */
export type FeedbackInput = Ratings & {
    client_id: string;
    competition: number;
    referee: number;
    mat: number | null;
    contest_number: number | null;
    contest_label: string;
    comment: string;
};

/** What the form needs to know about the competition. */
export type FeedbackFormType = {
    competition: number;
    event: number;
    event_name: string;
    start: string;
    referees: { id: number; name: string }[];
};

export async function getFeedbackForm(competition: number, signal: AbortSignal): Promise<FeedbackFormType> {
    return getRequest(`/api/feedback/form/?competition=${competition}`, signal);
}

/** A rating in words: the name of the position, or the two it lies between. */
export function ratingText(t: TFunction<"feedback">, criterion: Criterion, value: number): string {
    const name = (index: number) => t(`positions.${criterion.positions[index]}`);
    return value % 2 ? t("between", { first: name((value - 1) / 2), second: name((value + 1) / 2) }) : name(value / 2);
}

/** A saved entry, as the server gives it. */
export type FeedbackType = { [name in Criterion["name"]]: number | null } & {
    id: number;
    competition: number;
    event: number;
    event_name: string;
    event_start: string;
    referee: number;
    referee_name: string;
    author_name: string | null;
    mat: number | null;
    contest_number: number | null;
    contest_label: string;
    comment: string;
    created: string;
    can_edit: boolean;
    can_delete: boolean;
};

/** Which entries to list: of an event or of one referee. */
export type FeedbackFilter = { event?: number; referee?: number };

export type FeedbackPage = { count: number; results: FeedbackType[] };

/** The latest entries the user may read that match the filter. */
export async function listFeedback(filter: FeedbackFilter, signal: AbortSignal): Promise<FeedbackPage> {
    const params = new URLSearchParams({ page_size: "200" });
    if (filter.event) params.set("event", String(filter.event));
    if (filter.referee) params.set("referee", String(filter.referee));
    return getRequest(`/api/feedback/?${params}`, signal);
}

/** All the feedback about the user that they may read, the latest first. */
export async function listOwnFeedback(signal: AbortSignal): Promise<FeedbackType[]> {
    return getRequest("/api/feedback/user/", signal);
}

export async function getFeedback(id: number, signal: AbortSignal): Promise<FeedbackType> {
    return getRequest(`/api/feedback/${id}/`, signal);
}

/** Saves changes to an entry; a cleared criterion is sent as null. */
export async function changeFeedback(id: number, input: object): Promise<void> {
    await api.patch(`/api/feedback/${id}/`, input);
}

export async function deleteFeedback(id: number): Promise<void> {
    await api.delete(`/api/feedback/${id}/`);
}
