import { Alert, Container } from "react-bootstrap";
import { useTranslation } from "react-i18next";
import { type EventType } from "../../../lib/types";
import LoadingIndicator from "../../../components/LoadingIndicator";
import { filterWrapperText } from "../utils/Events";
import { useEventsQuery } from "../hooks/useEventsQueries";
import EventCard from "./EventCard";

function EventList({ searchTerm }: { searchTerm: string }) {
    const { t } = useTranslation("events");
    const eventsQuery = useEventsQuery();
    if (eventsQuery.isPending) return <LoadingIndicator />;
    if (eventsQuery.isError) {
        return (
            <Alert variant="danger" className="mt-3">
                {t("list.loadFailed")}
            </Alert>
        );
    }
    const events: EventType[] = eventsQuery.data ?? [];
    const shown = events.filter(filterWrapperText(searchTerm));
    if (shown.length === 0) {
        const term = searchTerm.trim();
        return (
            <p className="mt-3 text-body-secondary" role="status">
                {term && events.length > 0 ? t("list.noMatch", { term }) : t("list.none")}
            </p>
        );
    }
    return (
        <Container className="px-0 mt-3">
            <div className="d-flex flex-column gap-3">
                {shown.map((event) => (
                    <EventCard event={event} key={event.id} />
                ))}
            </div>
        </Container>
    );
}

export default EventList;
