import { Link } from "react-router-dom";
import { Card, Col } from "react-bootstrap";
import { useTranslation } from "react-i18next";
import { type EventType } from "../../../lib/types";
import { formattedDateRange } from "../../../lib/helper";
import { useAddressQuery } from "../../../hooks/useQueries";

function EventCard({ event }: { event: EventType }) {
    const { t } = useTranslation("events");
    const addressQuery = useAddressQuery(event.location.address);
    const city = addressQuery.data?.city;
    return (
        <Col>
            <Card className="h-100">
                <Card.Header className="d-flex flex-wrap justify-content-between column-gap-3 text-bg-primary">
                    <span>{formattedDateRange(event.start, event.end)}</span>
                    <span>
                        {event.location.name}
                        {city ? ` (${city})` : ""}
                    </span>
                </Card.Header>
                <Card.Body className="d-flex flex-column align-items-start">
                    <Card.Title as="h2" className="h5">
                        {event.name}
                    </Card.Title>
                    {event.info && <Card.Text>{event.info}</Card.Text>}
                    {(event.accommodations?.length ?? 0) > 0 && (
                        <Card.Text className="text-body-secondary small">
                            <i className="bi bi-house-door" aria-hidden="true" /> {t("request.available")}
                        </Card.Text>
                    )}
                    {/* stretched-link makes the whole card open the event. */}
                    <Link to={`/events/${event.id}`} className="btn btn-outline-primary stretched-link mt-auto">
                        {t("card.open")}
                        <span className="visually-hidden">: {event.name}</span>
                    </Link>
                </Card.Body>
            </Card>
        </Col>
    );
}

export default EventCard;
