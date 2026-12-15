import { useRecordTitle } from "../../../layouts/usePageTitle";
import { useState } from "react";
import { Alert, Button, Card, Col, Form, InputGroup, Row } from "react-bootstrap";
import { useTranslation } from "react-i18next";
import { Link } from "react-router-dom";
import LoadError from "../../../components/LoadError";
import QueryStatus from "../../../components/QueryStatus";
import LoadingIndicator from "../../../components/LoadingIndicator";
import { useLicenseQuery, useRefereesQuery } from "../../../hooks/useQueries";
import { EventType } from "../../../lib/types";
import { useCategoriesQuery, useEventApplicationsQuery } from "../hooks/useEventFormQueries";
import { useEventQuery } from "../hooks/useEventsQueries";
import { EventApplicationType } from "../utils/EventForm";
import EventSummary from "./EventSummary";
import CompetitionDay, { ApplicationStatus } from "./CompetitionDay";
import ExpenseForm from "./ExpenseForm";
import BookingList from "./BookingList";

/** Status counts over all days, in the order of the list. */
function StatusSummary({ applications }: { applications: EventApplicationType[] }) {
    const { t } = useTranslation(["events", "common", "grades", "invitations"]);
    const counts = new Map<number, { label: string; count: number; sample: EventApplicationType }>();
    [...applications]
        .sort((a, b) => b.status - a.status)
        .forEach((a) => {
            const entry = counts.get(a.status);
            if (entry) entry.count += 1;
            else counts.set(a.status, { label: a.status_display, count: 1, sample: a });
        });
    if (counts.size === 0) return null;
    return (
        <div className="d-flex flex-wrap gap-2" role="group" aria-label={t("details.byStatus")}>
            {[...counts.values()].map(({ label, count, sample }) => (
                <span key={label} className="d-inline-flex align-items-center gap-1">
                    <ApplicationStatus application={sample} /> <span className="small">{count}</span>
                </span>
            ))}
        </div>
    );
}

function EventDetailsContent({ event }: { event: EventType }) {
    const { t } = useTranslation(["events", "common", "grades", "invitations"]);
    const [search, setSearch] = useState("");
    const applications = useEventApplicationsQuery(event.id);
    const categories = useCategoriesQuery();
    const licenses = useLicenseQuery();
    const referees = useRefereesQuery();

    const queries = [applications, categories, licenses, referees];
    if (queries.some((q) => q.isLoading)) return <LoadingIndicator />;
    if (queries.some((q) => q.isError)) {
        return (
            <LoadError
                message={t("details.loadFailed")}
                onRetry={() => queries.filter((q) => q.isError).forEach((q) => q.refetch())}
            />
        );
    }

    const all = applications.data ?? [];
    const term = search.trim();
    const matches = term ? all.filter((a) => a.name.toLowerCase().includes(term.toLowerCase())) : all;
    const lookups = {
        categories: categories.data ?? [],
        licenses: licenses.data ?? [],
        referees: referees.data ?? [],
    };

    return (
        <>
            <Card className="mb-4 shadow-sm">
                <Card.Body>
                    <Row className="g-3 align-items-center">
                        <Col md={7}>
                            <InputGroup>
                                <InputGroup.Text>
                                    <i className="bi bi-search" aria-hidden="true" />
                                </InputGroup.Text>
                                <Form.Control
                                    type="search"
                                    placeholder={t("details.searchPlaceholder")}
                                    aria-label={t("details.searchLabel")}
                                    value={search}
                                    onChange={(e) => setSearch(e.target.value)}
                                />
                                {search && (
                                    <Button variant="outline-secondary" onClick={() => setSearch("")}>
                                        {t("common:actions.clear")}
                                    </Button>
                                )}
                            </InputGroup>
                            {term && (
                                <div className="small mt-2" role="status">
                                    {matches.length === 0
                                        ? t("details.noApplication", { term })
                                        : t("details.matching", { count: matches.length, term })}
                                </div>
                            )}
                        </Col>
                        <Col md={5}>
                            <div className="small text-body-secondary mb-1">
                                {t("details.applications", { count: all.length })}
                            </div>
                            <StatusSummary applications={term ? matches : all} />
                        </Col>
                    </Row>
                </Card.Body>
            </Card>

            {event.competitions?.map((competition) => (
                <CompetitionDay
                    key={competition.id}
                    competition={competition}
                    applications={matches.filter((a) => a.competition === competition.id)}
                    total={all.filter((a) => a.competition === competition.id).length}
                    search={term}
                    lookups={lookups}
                />
            ))}
        </>
    );
}

function OverviewPage({ event }: { event: EventType }) {
    const { t } = useTranslation(["events", "common", "grades", "invitations"]);
    useRecordTitle(event.name);
    if (!event.can_view_details) {
        return (
            <>
                <h1>{t("common:titles.applicationsOverview")}</h1>
                <Alert variant="warning">{t("details.forbidden")}</Alert>
            </>
        );
    }

    return (
        <div className="mb-5">
            <div className="d-flex flex-wrap justify-content-between align-items-start gap-2 mb-3">
                <div>
                    <h1 className="mb-1">{event.name}</h1>
                    <EventSummary event={event} />
                </div>
                <div className="d-flex flex-wrap gap-2">
                    <Link to={`/events/${event.id}`} className="btn btn-outline-secondary">
                        <i className="bi bi-arrow-left" aria-hidden="true" /> {t("grades:page.back")}
                    </Link>
                    {event.can_edit && (
                        <Link to={`/events/${event.id}/edit`} className="btn btn-outline-primary">
                            <i className="bi bi-pencil" aria-hidden="true" /> {t("common:actions.edit")}
                        </Link>
                    )}
                </div>
            </div>
            <EventDetailsContent event={event} />
            {event.can_manage_accommodation && <BookingList event={event.id} />}
            {event.can_download_expenses && <ExpenseForm event={event.id} />}
        </div>
    );
}

/** All details of an event with its applications, without editing. */
function EventApplicationsOverview({ pk }: { pk: number }) {
    const { t } = useTranslation(["events", "common", "grades", "invitations"]);
    const eventQuery = useEventQuery(pk);
    return (
        <QueryStatus query={eventQuery} title={t("common:titles.applicationsOverview")} loadError={t("edit.loadError")}>
            {(event) => <OverviewPage event={event} />}
        </QueryStatus>
    );
}

export default EventApplicationsOverview;
