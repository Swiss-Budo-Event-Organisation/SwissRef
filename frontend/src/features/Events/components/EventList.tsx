import { Alert, Container, Form } from "react-bootstrap";
import { useTranslation } from "react-i18next";
import { type EventType } from "../../../lib/types";
import LoadingIndicator from "../../../components/LoadingIndicator";
import { filterWrapperText, isRelevantEvent } from "../utils/Events";
import { useSearchParam } from "../../../hooks/useUrlState";
import { useEventsQuery } from "../hooks/useEventsQueries";
import EventCard from "./EventCard";

function EventList({ searchTerm }: { searchTerm: string }) {
    const { t } = useTranslation("events");
    const eventsQuery = useEventsQuery();
    // Kept in the URL: "all" shows every event, otherwise only those that concern the user.
    const [showAll, setShowAll] = useSearchParam("all");
    if (eventsQuery.isPending) return <LoadingIndicator />;
    if (eventsQuery.isError) {
        return (
            <Alert variant="danger" className="mt-3">
                {t("list.loadFailed")}
            </Alert>
        );
    }
    const events: EventType[] = eventsQuery.data ?? [];
    const everything = showAll === "1";
    const relevant = everything ? events : events.filter(isRelevantEvent);
    const shown = relevant.filter(filterWrapperText(searchTerm));
    const toggle = (
        <Form.Check
            type="switch"
            id="only-applicable-events"
            className="mt-3"
            label={t("list.onlyApplicable")}
            checked={!everything}
            onChange={(e) => setShowAll(e.target.checked ? "" : "1")}
        />
    );
    if (shown.length === 0) {
        const term = searchTerm.trim();
        const none = relevant.length === 0 && events.length > 0 ? t("list.noneApplicable") : t("list.none");
        return (
            <>
                {toggle}
                <p className="mt-3 text-body-secondary" role="status">
                    {term && relevant.length > 0 ? t("list.noMatch", { term }) : none}
                </p>
            </>
        );
    }
    return (
        <Container className="px-0 mt-3">
            {toggle}
            <div className="d-flex flex-column gap-3 mt-3">
                {shown.map((event) => (
                    <EventCard event={event} key={event.id} />
                ))}
            </div>
        </Container>
    );
}

export default EventList;
