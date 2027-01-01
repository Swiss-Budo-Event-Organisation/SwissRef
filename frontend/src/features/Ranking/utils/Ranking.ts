import { getRequest } from "../../../lib/api";

export const PERIODS = [
    "current_year",
    "last_year",
    "current_and_last_year",
    "rolling_12_months",
    "rolling_24_months",
] as const;

export type Period = (typeof PERIODS)[number];

export const DEFAULT_PERIOD: Period = "rolling_12_months";

export type RankingFilter = { period: Period; categories: number[] };

export type RankedReferee = {
    position: number;
    referee: number;
    name: string;
    /** The number of graded events. */
    events: number;
    /** A decimal with one place, as the server sends it; null without a grade. */
    average: string | null;
    /** The grade by the id of the event, only with the details. */
    grades?: Record<string, string>;
};

export type RankedCategory = { id: number; name: string };

export type RankedEvent = {
    id: number;
    name: string;
    start: string;
    /** The one category of all its competitions; null with several. */
    category: RankedCategory | null;
};

/** The number of colours for categories, see .category-colour-* in main.scss. */
const CATEGORY_COLOURS = 8;

/** The class of the category's colour. It follows the id, so no filter changes it. */
export function categoryColour(category: RankedCategory): string {
    return `category-colour-${category.id % CATEGORY_COLOURS}`;
}

export type RankingType = {
    /** Whether the user may see the grade of each event. */
    can_view_details: boolean;
    referees: RankedReferee[];
    events?: RankedEvent[];
};

/** The filter as the query of the page's address, without the defaults. */
export function filterParams({ period, categories }: RankingFilter): URLSearchParams {
    const params = new URLSearchParams();
    if (period !== DEFAULT_PERIOD) params.set("period", period);
    categories.forEach((category) => params.append("category", String(category)));
    return params;
}

/** The filter in the query of the page's address; what is invalid there is left out. */
export function filterFromParams(params: URLSearchParams): RankingFilter {
    const period = PERIODS.find((p) => p === params.get("period")) ?? DEFAULT_PERIOD;
    const categories = params
        .getAll("category")
        .map(Number)
        .filter((id) => Number.isInteger(id) && id > 0);
    return { period, categories };
}

export async function getRanking(filter: RankingFilter, details: boolean, signal: AbortSignal): Promise<RankingType> {
    const params = filterParams(filter);
    if (details) params.set("details", "true");
    const query = params.toString();
    return getRequest(`/api/ranking/${query ? `?${query}` : ""}`, signal);
}
