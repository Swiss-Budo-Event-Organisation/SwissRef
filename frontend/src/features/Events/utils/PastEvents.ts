import i18n from "../../../i18n";
import { getRequest } from "../../../lib/api";
import { LocationType } from "../../../lib/types";

/** A competition whose attendance has not been confirmed for every invited referee. */
export type OpenCompetitionType = {
    id: number;
    start: string;
    info: string;
    /** How many invited referees have no attendance yet. */
    open_attendance: number;
    head_referee: string | null;
};

/** A past event, with its competitions with open attendance the user may confirm. */
export type PastEventType = {
    id: number;
    name: string;
    location: LocationType;
    start: string;
    end: string | null;
    info: string;
    /** Whether the attendance of every started competition is recorded, whoever its head referee is. */
    attendance_complete: boolean;
    open_competitions: OpenCompetitionType[];
};

/**
 * Whether an event has all attendance recorded, by colour and by an icon
 * and text, for those who can't tell the colours apart.
 */
export const ATTENDANCE_STATE = {
    complete: {
        variant: "success",
        icon: "bi-check-circle-fill",
        get label() {
            return i18n.t("events:past.recorded");
        },
    },
    missing: {
        variant: "warning",
        icon: "bi-exclamation-triangle-fill",
        get label() {
            return i18n.t("events:past.missing");
        },
    },
} as const;

export type PastEventPageType = {
    count: number;
    next: string | null;
    previous: string | null;
    results: PastEventType[];
};

/**
 * The tabs of the past events: those with open attendance the user is the
 * head referee of, those of every head referee (staff members only), and all.
 */
export type PastEventsTab = "mine" | "open" | "all";

export const PAST_EVENT_TABS: { key: PastEventsTab; title: string; allOnly?: boolean }[] = [
    {
        key: "mine",
        get title() {
            return i18n.t("events:past.tabs.mine");
        },
    },
    {
        key: "open",
        get title() {
            return i18n.t("events:past.tabs.open");
        },
        allOnly: true,
    },
    {
        key: "all",
        get title() {
            return i18n.t("events:past.tabs.all");
        },
    },
];

/** What the server is asked for in a tab. */
const ATTENDANCE: Record<PastEventsTab, string | undefined> = { mine: "mine", open: "all", all: undefined };

/**
 * The advanced filter, all optional: the event starts between the dates
 * (YYYY-MM-DD, both included), takes place at a location matching
 * `location` and has a competition in one of the categories.
 */
export type PastEventsFilterType = {
    start_after: string;
    start_before: string;
    location: string;
    category: number[];
};

export const NO_FILTER: PastEventsFilterType = { start_after: "", start_before: "", location: "", category: [] };

export function isEmptyFilter(filter: PastEventsFilterType): boolean {
    return !filter.start_after && !filter.start_before && !filter.location.trim() && filter.category.length === 0;
}

/** The query string of a page of past events in the tab, matching the search and filter. */
export function pastEventsQuery(
    page: number,
    tab: PastEventsTab,
    search: string,
    filter: PastEventsFilterType = NO_FILTER,
): string {
    const params = new URLSearchParams();
    const attendance = ATTENDANCE[tab];
    if (attendance) params.append("attendance", attendance);
    if (search.trim()) params.append("search", search.trim());
    if (filter.start_after) params.append("start_after", filter.start_after);
    if (filter.start_before) params.append("start_before", filter.start_before);
    if (filter.location.trim()) params.append("location", filter.location.trim());
    filter.category.forEach((category) => params.append("category", String(category)));
    if (page > 1) params.append("page", String(page));
    const query = params.toString();
    return query ? `?${query}` : "";
}

export async function getPastEvents(
    page: number,
    signal: AbortSignal,
    tab: PastEventsTab,
    search: string,
    filter?: PastEventsFilterType,
): Promise<PastEventPageType> {
    return getRequest(`/api/events/past/${pastEventsQuery(page, tab, search, filter)}`, signal);
}
