/**
 * The user's calendar feed: their events as an .ics file that calendar apps
 * subscribe to by its URL (see backend/calendars). The URL is personal; a
 * new one replaces it.
 */
import api, { getRequest } from "./api";

export type CalendarFeed = {
    enabled: boolean;
    /** The URL to subscribe to; null while the feed is off. */
    url: string | null;
};

export function getCalendarFeed(signal: AbortSignal): Promise<CalendarFeed> {
    return getRequest<CalendarFeed>("/api/calendar/", signal);
}

export async function setCalendarFeed(enabled: boolean): Promise<CalendarFeed> {
    return (await api.put<CalendarFeed>("/api/calendar/", { enabled })).data;
}

export async function resetCalendarFeed(): Promise<CalendarFeed> {
    return (await api.post<CalendarFeed>("/api/calendar/reset/")).data;
}
