import { errorDetail, errorMessages, httpStatus } from "../../../lib/errors";
import i18n from "../../../i18n";
import api from "../../../lib/api";
import { getUser } from "../../../lib/auth";
import { AccommodationRequestInput, CompetitionType } from "../../../lib/types";
import { formatDate, extractTime } from "../../../lib/helper";

/**
 * Why registration is not open, or null if it is. Mirrors
 * Competition.registration_open in the backend: without an opening date
 * registration is open right away, without a closing date until the start.
 */
export function registrationClosedReason(competition: CompetitionType, now: Date = new Date()): string | null {
    if (!competition.application) return i18n.t("events:registration.impossible");
    if (competition.application_open && now < new Date(competition.application_open)) {
        const opens = competition.application_open;
        return i18n.t("events:registration.opens", { date: formatDate(new Date(opens)), time: extractTime(opens) });
    }
    if (now > new Date(competition.application_close ?? competition.start)) return i18n.t("events:registration.closed");
    return null;
}

/**
 * Applies the logged-in user for the competition, with their accommodation
 * request when it is the first application for an event that offers
 * accommodation.
 */
export async function applyForCompetition(id: number, accommodationRequest?: AccommodationRequestInput) {
    const body = { competition: id, user: getUser() };
    return api.post(
        "/api/applications/",
        accommodationRequest ? { ...body, accommodation_request: accommodationRequest } : body,
    );
}

/** Withdraws one of the logged-in user's applications. */
export async function cancelOwnApplication(id: number) {
    return api.post(`/api/applications/${id}/cancel/`);
}

/** What to tell the user when applying, or withdrawing with another fallback, failed. */
export function applyErrorMessages(error: unknown, fallback = i18n.t("events:registration.failed")): string[] {
    const status = httpStatus(error);
    if (status === 400) {
        const messages = errorMessages(error, fallback);
        if (messages.length > 0) return messages;
    }
    if (status === 403) return [errorDetail(error) ?? i18n.t("events:registration.forbidden")];
    return [fallback];
}
