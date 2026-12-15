import { Link } from "react-router-dom";
import { Badge, Card } from "react-bootstrap";
import { useTranslation } from "react-i18next";
import { type EventType } from "../../../lib/types";
import { formattedDateRange } from "../../../lib/helper";
import { useAddressQuery } from "../../../hooks/useQueries";
import { useCategoriesQuery } from "../hooks/useEventFormQueries";

function EventCard({ event }: { event: EventType }) {
    const { t } = useTranslation("events");
    const addressQuery = useAddressQuery(event.location.address);
    const city = addressQuery.data?.city;
    // The list already carries the competitions with their category ids;
    // the names come from one cached request shared by all cards.
    const categoriesQuery = useCategoriesQuery();
    const competitions = event.competitions ?? [];
    const names = new Map((categoriesQuery.data ?? []).map((c) => [c.id, c.name]));
    const categories = [...new Set(competitions.flatMap((c) => c.category))]
        .map((id) => names.get(id))
        .filter((name): name is string => !!name)
        .sort((a, b) => a.localeCompare(b));
    return (
        <Card>
            <Card.Header className="d-flex flex-wrap justify-content-between column-gap-3 text-bg-primary">
                <span>{formattedDateRange(event.start, event.end)}</span>
                <span>
                    {event.location.name}
                    {city ? ` (${city})` : ""}
                </span>
            </Card.Header>
            {/* Text on the left, actions on the right; they stack on narrow screens. */}
            <Card.Body className="d-flex flex-column flex-md-row gap-3 align-items-md-center justify-content-md-between">
                <div className="flex-md-grow-1">
                    <Card.Title as="h2" className="h5">
                        {event.name}
                    </Card.Title>
                    {event.info && <Card.Text className="mb-1">{event.info}</Card.Text>}
                    {competitions.length > 0 && (
                        <div className="small text-body-secondary d-flex flex-wrap align-items-center gap-2">
                            <span>
                                <i className="bi bi-trophy" aria-hidden="true" />{" "}
                                {t("card.competitions", { count: competitions.length })}
                            </span>
                            {categories.length > 0 && (
                                <ul className="list-inline mb-0" aria-label={t("card.categories")}>
                                    {categories.map((name) => (
                                        <li key={name} className="list-inline-item me-1">
                                            <Badge bg="secondary" pill>
                                                {name}
                                            </Badge>
                                        </li>
                                    ))}
                                </ul>
                            )}
                        </div>
                    )}
                </div>
                <div className="d-flex flex-column align-items-start align-items-md-end gap-2 flex-md-shrink-0">
                    {(event.accommodations?.length ?? 0) > 0 && (
                        <span className="text-body-secondary small">
                            <i className="bi bi-house-door" aria-hidden="true" /> {t("request.available")}
                        </span>
                    )}
                    {/* stretched-link makes the whole card open the event. */}
                    <Link to={`/events/${event.id}`} className="btn btn-outline-primary stretched-link">
                        {t("card.open")}
                        <span className="visually-hidden">: {event.name}</span>
                    </Link>
                </div>
            </Card.Body>
        </Card>
    );
}

export default EventCard;
