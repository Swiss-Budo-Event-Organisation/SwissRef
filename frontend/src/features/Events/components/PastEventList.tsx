import { ReactNode, useMemo } from "react";
import { Alert, Button, Form, InputGroup, Nav } from "react-bootstrap";
import { useTranslation } from "react-i18next";
import LoadingIndicator from "../../../components/LoadingIndicator";
import { errorMessages } from "../../../lib/errors";
import { useDebounce } from "../../../hooks/useDebounce";
import { useFilterParams, useSearchParam } from "../../../hooks/useUrlState";
import { useCanSeeAllAttendance } from "../../../hooks/usePermissions";
import { usePastEventsQuery } from "../hooks/useEventsQueries";
import {
    ATTENDANCE_STATE,
    isEmptyFilter,
    NO_FILTER,
    PAST_EVENT_TABS,
    PastEventsFilterType,
    PastEventsTab,
} from "../utils/PastEvents";
import PastEventCard from "./PastEventCard";
import PastEventFilterForm from "./PastEventFilterForm";

/** What the colours of the events mean, also in words for those who can't tell them apart. */
function Legend() {
    const { t } = useTranslation(["events", "common"]);
    const { complete, missing } = ATTENDANCE_STATE;
    return (
        <p className="small text-body-secondary d-flex flex-wrap column-gap-3 row-gap-1 mb-2">
            <span>
                <i className={`bi ${complete.icon} text-${complete.variant}-emphasis me-1`} aria-hidden="true" />
                {t("past.legendComplete", { label: complete.label })}
            </span>
            <span>
                <i className={`bi ${missing.icon} text-${missing.variant}-emphasis me-1`} aria-hidden="true" />
                {t("past.legendMissing", { label: missing.label })}
            </span>
        </p>
    );
}

/** How many events a tab has, shown next to its title. */
function TabCount({ count }: { count: number | undefined }) {
    if (!count) return null;
    return (
        <>
            {" "}
            <span className="badge rounded-pill text-bg-warning ms-1">{count}</span>
        </>
    );
}

/**
 * The past events in three tabs: those with attendance open for the user
 * as head referee, those with attendance open for any head referee (staff
 * members only), and all past events with a search and an advanced filter.
 * The search applies to every tab, the filter to all past events.
 */
function PastEventList() {
    const { t } = useTranslation(["events", "common"]);
    const canSeeAll = useCanSeeAllAttendance();
    const tabs = useMemo(() => PAST_EVENT_TABS.filter((item) => !item.allOnly || canSeeAll), [canSeeAll]);
    // Kept in the URL: going back from an event shows the list as it was left.
    const [search, setSearch] = useSearchParam("q");
    const debounced = useDebounce(search, search, 400);
    const [filterValues, setFilterValues] = useFilterParams<PastEventsFilterType>(NO_FILTER);
    const filter = isEmptyFilter(filterValues) ? null : filterValues;
    const setFilter = (next: PastEventsFilterType | null) => setFilterValues(next ?? NO_FILTER);

    // The unfiltered open tabs, for their counts and to pick the first tab.
    const mineQuery = usePastEventsQuery("mine");
    const openQuery = usePastEventsQuery("open", "", NO_FILTER, Boolean(canSeeAll));
    const counts: Partial<Record<PastEventsTab, number>> = {
        mine: mineQuery.data?.pages[0]?.count,
        open: openQuery.data?.pages[0]?.count,
    };
    const [chosenTab, setChosenTab] = useSearchParam("tab");
    const chosen = tabs.find((item) => item.key === chosenTab)?.key ?? null;
    const setChosen = (key: PastEventsTab) => setChosenTab(key);
    // Until a tab is chosen, the own open attendance is shown if there is any.
    const tab: PastEventsTab | null = chosen ?? (mineQuery.isPending ? null : counts.mine ? "mine" : "all");

    const query = usePastEventsQuery(
        tab ?? "all",
        debounced,
        tab === "all" ? (filter ?? NO_FILTER) : NO_FILTER,
        tab !== null,
    );
    const pages = query.data?.pages;
    const events = useMemo(() => pages?.flatMap((page) => page.results) ?? [], [pages]);
    const total = pages?.[0]?.count ?? 0;

    let content: ReactNode;
    if (tab === null || query.isPending) {
        content = <LoadingIndicator />;
    } else if (query.isError) {
        content = (
            <Alert variant="danger" className="d-flex flex-wrap align-items-center gap-2">
                <span className="me-auto">{errorMessages(query.error, t("events:past.loadFailed")).join(" ")}</span>
                <Button variant="outline-danger" size="sm" onClick={() => query.refetch()}>
                    {t("common:actions.tryAgain")}
                </Button>
            </Alert>
        );
    } else if (events.length === 0) {
        const term = debounced.trim();
        content = (
            <p className="text-body-secondary" role="status">
                {term || (tab === "all" && filter) ? t("past.noMatch") : t(`past.empty.${tab}`)}
            </p>
        );
    } else {
        content = (
            <>
                <Legend />
                {events.map((event) => (
                    <PastEventCard key={event.id} event={event} showHeadReferee={tab !== "mine"} />
                ))}
                {query.hasNextPage && (
                    <div className="d-flex flex-column align-items-center gap-1 mt-3">
                        <span className="small text-body-secondary">
                            {t("past.loaded", { loaded: events.length, count: total })}
                        </span>
                        <Button
                            variant="outline-primary"
                            onClick={() => query.fetchNextPage()}
                            disabled={query.isFetchingNextPage}
                        >
                            {query.isFetchingNextPage ? t("common:loading") : t("past.loadOlder")}
                        </Button>
                    </div>
                )}
            </>
        );
    }

    return (
        <>
            <Form onSubmit={(e) => e.preventDefault()} role="search" className="mb-3">
                <InputGroup>
                    <InputGroup.Text>
                        <i className="bi bi-search" aria-hidden="true" />
                    </InputGroup.Text>
                    <Form.Control
                        type="search"
                        placeholder={t("past.searchPlaceholder")}
                        aria-label={t("past.searchLabel")}
                        value={search}
                        onChange={(e) => setSearch(e.target.value.trimStart())}
                    />
                    {search && (
                        <Button variant="outline-secondary" onClick={() => setSearch("")}>
                            {t("common:actions.clear")}
                        </Button>
                    )}
                </InputGroup>
            </Form>
            <Nav
                variant="tabs"
                activeKey={tab ?? undefined}
                onSelect={(key) => key && setChosen(key as PastEventsTab)}
                // One row of tabs that scrolls sideways on small screens.
                className="mb-3 flex-nowrap overflow-x-auto overflow-y-hidden text-nowrap pt-1 px-1"
                aria-label={t("past.tabsLabel")}
                role="tablist"
            >
                {tabs.map(({ key, title }) => (
                    <Nav.Item key={key} role="presentation">
                        <Nav.Link eventKey={key} id={`past-tab-${key}`} aria-controls="past-panel">
                            {title}
                            <TabCount count={counts[key]} />
                        </Nav.Link>
                    </Nav.Item>
                ))}
            </Nav>
            <div role="tabpanel" id="past-panel" aria-labelledby={tab ? `past-tab-${tab}` : undefined}>
                {tab === "all" && <PastEventFilterForm onFilter={setFilter} active={filter} />}
                {query.isSuccess && events.length > 0 && (debounced.trim() || (tab === "all" && filter)) && (
                    <p className="small text-body-secondary" role="status">
                        {t("past.found", { count: total })}
                    </p>
                )}
                {content}
            </div>
        </>
    );
}

export default PastEventList;
