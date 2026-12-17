import { Alert, Container } from "react-bootstrap";
import { useTranslation } from "react-i18next";
import { type EventType } from "../../../lib/types";
import LoadingIndicator from "../../../components/LoadingIndicator";
import { filterWrapperText, isMyEvent } from "../utils/Events";
import { useEventsQuery } from "../hooks/useEventsQueries";
import EventCard from "./EventCard";

function EventList({ searchTerm, everything }: { searchTerm: string; everything: boolean }) {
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
    const relevant = everything ? events : events.filter(isMyEvent);
    const shown = relevant.filter(filterWrapperText(searchTerm));
    if (shown.length === 0) {
        const term = searchTerm.trim();
        const none = relevant.length === 0 && events.length > 0 ? t("list.noneMine") : t("list.none");
        return (
            <>
                <p className="mt-3 text-body-secondary" role="status">
                    {term && relevant.length > 0 ? t("list.noMatch", { term }) : none}
                </p>
            </>
        );
    }
    return (
        <Container className="px-0 mt-3">
            <div className="d-flex flex-column gap-3 mt-3">
                {shown.map((event) => (
                    <EventCard event={event} key={event.id} />
                ))}
            </div>
        </Container>
    );
}

export default EventList;
