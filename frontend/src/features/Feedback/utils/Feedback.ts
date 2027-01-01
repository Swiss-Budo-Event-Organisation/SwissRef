import { getRequest } from "../../../lib/api";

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
