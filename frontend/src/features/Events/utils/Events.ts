import { isActiveStatus } from "./Application";
import { type EventType } from "../../../lib/types";
import { getRequest } from "../../../lib/api";
import { formattedDateRange } from "../../../lib/helper";

function includes(text: string, fields: string[]) {
    const lowerCaseText = text.toLowerCase();
    for (let i = 0; i < fields.length; i++) {
        if (fields[i].toLowerCase().includes(lowerCaseText)) return true;
    }
    return false;
}
export function filterWrapperText(text: string) {
    if (text.length == 0) return () => true;
    return (event: EventType) => {
        return includes(text, [
            // search in the following fields
            event.name,
            event.info,
            formattedDateRange(event.start, event.end),
            event.location.name,
        ]);
    };
}

export async function getEvents(signal: AbortSignal): Promise<EventType[]> {
    return getRequest("/api/events/future/", signal);
}

export async function getEvent(pk: number, signal: AbortSignal): Promise<EventType> {
    return getRequest(`/api/events/${pk}/`, signal);
}

/**
 * Whether the event is one of the user's: it has a category they are a member,
 * admin or observer of, they may apply for one of its competitions (permission
 * and category; the license and the registration period do not matter), have an
 * active application, or manage or invite for it.
 */
export function isMyEvent(event: EventType): boolean {
    if (event.can_edit || event.in_my_categories) return true;
    return (event.competitions ?? []).some(
        (competition) =>
            competition.can_apply !== false ||
            competition.can_invite ||
            (competition.own_application && isActiveStatus(competition.own_application.status)),
    );
}
