import { useRecordTitle } from "../../../layouts/usePageTitle";
import { ReactNode } from "react";
import { Container, Row } from "react-bootstrap";
import { useTranslation } from "react-i18next";
import { Link } from "react-router-dom";
import CompetitionDetail from "./CompetitionDetail";
import { CompetitionType, EventType } from "../../../lib/types";
import BackButton from "../../../components/BackButton";
import QueryStatus from "../../../components/QueryStatus";
import { useEventQuery } from "../hooks/useEventsQueries";
import EventSummary from "./EventSummary";
import FeedbackList from "../../Feedback/components/FeedbackList";
import EventGrades from "../../Grades/components/EventGrades";
import OwnAccommodation from "./OwnAccommodation";
import ExpenseForm from "./ExpenseForm";
import EventCollection from "../../Shop/components/EventCollection";
import { MARK_COLLECTION, useHasPermission } from "../../../hooks/usePermissions";
import AuditLog from "../../AuditLog/components/AuditLog";
import { EVENT_LOG_TYPES } from "../../AuditLog/utils/AuditLog";

function Structure({ count, children }: { count: number; children: ReactNode }) {
    if (count < 2) {
        return children;
    }
    return (
        <Container className="px-0 mt-2">
            <Row xs={1} lg={2} className="g-2">
                {children}
            </Row>
        </Container>
    );
}

function EventContent({ event }: { event: EventType }) {
    const { t } = useTranslation(["events", "common"]);
    useRecordTitle(event.name);
    const marks = useHasPermission(MARK_COLLECTION) === true;
    const competitions = event.competitions ?? [];
    return (
        <>
            <div className="d-flex flex-wrap justify-content-between align-items-start gap-2 mb-4">
                <div>
                    <h1 className="mb-1">{event.name}</h1>
                    <EventSummary event={event} />
                </div>
                <div className="d-flex flex-wrap gap-2">
                    {event.can_view_details && (
                        <Link to={`/events/${event.id}/details`} className="btn btn-outline-primary">
                            <i className="bi bi-list-check" aria-hidden="true" />{" "}
                            {t("common:titles.applicationsOverview")}
                        </Link>
                    )}
                    {event.can_edit && (
                        <Link to={`/events/${event.id}/edit`} className="btn btn-outline-primary">
                            <i className="bi bi-pencil" aria-hidden="true" /> {t("common:actions.edit")}
                        </Link>
                    )}
                </div>
            </div>
            <OwnAccommodation event={event} />
            {competitions.length === 0 ? (
                <p className="text-body-secondary" role="status">
                    {t("detail.noDays")}
                </p>
            ) : (
                <Structure count={competitions.length}>
                    {competitions.map((elem: CompetitionType) => (
                        <CompetitionDetail competition={elem} event={event} key={elem.id} />
                    ))}
                </Structure>
            )}
            <EventGrades event={event.id} />
            <FeedbackList filter={{ event: event.id }} />
            {marks && <EventCollection event={event.id} />}
            <AuditLog className="mt-4" target={`competition.event:${event.id}`} types={EVENT_LOG_TYPES} />
            {/* Those who see the details page find it there. */}
            {event.can_download_expenses && !event.can_view_details && <ExpenseForm event={event.id} />}
        </>
    );
}

function EventDetail({ pk }: { pk: number }) {
    const { t } = useTranslation(["events", "common"]);
    const eventQuery = useEventQuery(pk);
    return (
        <>
            <BackButton fallback="/events" />
            <QueryStatus query={eventQuery} title={t("common:titles.event")} loadError={t("edit.loadError")}>
                {(event) => <EventContent event={event} />}
            </QueryStatus>
        </>
    );
}

export default EventDetail;
