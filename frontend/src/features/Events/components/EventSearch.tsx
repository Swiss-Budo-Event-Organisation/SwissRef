import DateField from "../../../components/DateField";
import { FormEvent, useMemo, useState } from "react";
import { Alert, Badge, Button, Card, Col, Form, Row, Table } from "react-bootstrap";
import { Link } from "react-router-dom";
import { useTranslation } from "react-i18next";
import { toast } from "react-toastify";
import LoadingIndicator from "../../../components/LoadingIndicator";
import MultiSelectDropdown from "../../../components/MultiSelectDropdown";
import { errorDetail } from "../../../lib/errors";
import { formattedDateRange } from "../../../lib/helper";
import { useFilterParams } from "../../../hooks/useUrlState";
import { useEventAction } from "../hooks/useEventAction";
import { useCategoriesQuery, useEventSearchQuery } from "../hooks/useEventFormQueries";
import { categoryOptions, EventStatus } from "../utils/EventForm";
import {
    ALL_STATUSES,
    EVENT_STATUS,
    eventStatusLabel,
    EventSearchType,
    FoundEventType,
    NO_CRITERIA,
} from "../utils/EventSearch";

/** The status of an event as a badge: colour, icon and name. */
export function EventStatusBadge({ status }: { status: FoundEventType["status"] }) {
    const { variant, icon } = EVENT_STATUS[status];
    return (
        <Badge bg={variant} text={["warning", "info"].includes(variant) ? "dark" : undefined}>
            <i className={`bi ${icon} me-1`} aria-hidden="true" />
            {eventStatusLabel(status)}
        </Badge>
    );
}

function SearchForm({
    initial,
    onSearch,
}: {
    initial: EventSearchType;
    onSearch: (criteria: EventSearchType) => void;
}) {
    const { t } = useTranslation(["events", "user", "common"]);
    const [criteria, setCriteria] = useState<EventSearchType>(initial);
    const set = (changes: Partial<EventSearchType>) => setCriteria((current) => ({ ...current, ...changes }));
    const categoriesQuery = useCategoriesQuery();
    const categories = categoriesQuery.data;
    const options = useMemo(() => categoryOptions(categories ?? []), [categories]);
    const statusOptions = ALL_STATUSES.map((status) => ({ value: status, label: eventStatusLabel(status) }));

    function submit(e: FormEvent) {
        e.preventDefault();
        onSearch(criteria);
    }

    return (
        <Card className="mb-4" as="section" aria-label={t("search.criteria")}>
            <Card.Body>
                <Form onSubmit={submit} aria-label={t("search.criteria")}>
                    <p className="small text-body-secondary">{t("search.intro")}</p>
                    <Row className="g-2">
                        <Form.Group as={Col} sm={6} lg={4} controlId="search-start-after">
                            <Form.Label className="small mb-1">{t("search.from")}</Form.Label>
                            <DateField
                                onlyDays
                                value={criteria.start_after}
                                max={criteria.start_before || undefined}
                                onChange={(start_after) => set({ start_after })}
                            />
                        </Form.Group>
                        <Form.Group as={Col} sm={6} lg={4} controlId="search-start-before">
                            <Form.Label className="small mb-1">{t("search.until")}</Form.Label>
                            <DateField
                                onlyDays
                                value={criteria.start_before}
                                min={criteria.start_after || undefined}
                                onChange={(start_before) => set({ start_before })}
                            />
                        </Form.Group>
                        <Form.Group as={Col} sm={12} lg={4} controlId="search-location">
                            <Form.Label className="small mb-1">{t("user:historic.location")}</Form.Label>
                            <Form.Control
                                type="search"
                                value={criteria.location}
                                placeholder={t("user:historic.locationPlaceholder")}
                                onChange={(e) => set({ location: e.target.value })}
                            />
                        </Form.Group>
                        <Form.Group as={Col} sm={6}>
                            <Form.Label className="small mb-1" htmlFor="search-status">
                                {t("form.status")}
                            </Form.Label>
                            <MultiSelectDropdown
                                id="search-status"
                                options={statusOptions}
                                selected={criteria.status}
                                onChange={(status) => set({ status })}
                                placeholder={t("search.anyStatus")}
                                searchPlaceholder={t("search.searchStatus")}
                            />
                        </Form.Group>
                        <Form.Group as={Col} sm={6}>
                            <Form.Label className="small mb-1" htmlFor={categories ? "search-category" : undefined}>
                                {t("filter.category")}
                            </Form.Label>
                            {categories ? (
                                <MultiSelectDropdown
                                    id="search-category"
                                    options={options}
                                    selected={criteria.category}
                                    onChange={(category) => set({ category })}
                                    placeholder={t("filter.anyCategory")}
                                    searchPlaceholder={t("filter.searchCategory")}
                                />
                            ) : categoriesQuery.isError ? (
                                <div className="d-flex flex-wrap align-items-center gap-2 small">
                                    <span className="text-danger">{t("filter.categoriesFailed")}</span>
                                    <Button
                                        variant="outline-danger"
                                        size="sm"
                                        onClick={() => categoriesQuery.refetch()}
                                    >
                                        {t("common:actions.tryAgain")}
                                    </Button>
                                </div>
                            ) : (
                                <div>
                                    <LoadingIndicator center={false} size="sm" />
                                </div>
                            )}
                        </Form.Group>
                        <Col xs={12} className="d-flex justify-content-end gap-2">
                            <Button variant="outline-secondary" onClick={() => setCriteria(NO_CRITERIA)}>
                                {t("user:historic.reset")}
                            </Button>
                            <Button type="submit">
                                <i className="bi bi-search me-1" aria-hidden="true" /> {t("user:historic.search")}
                            </Button>
                        </Col>
                    </Row>
                </Form>
            </Card.Body>
        </Card>
    );
}

/** What may be done with a found event, by its status and the user's permissions. */
function Actions({
    event,
    run,
    busy,
}: {
    event: FoundEventType;
    run: ReturnType<typeof useEventAction>["run"];
    busy: boolean;
}) {
    const { t } = useTranslation("events");
    const retired = event.status === EventStatus.ARCHIVED || event.status === EventStatus.DELETED;
    const mayReactivate = event.status === EventStatus.DELETED ? event.can_delete : event.can_edit;
    const named = (label: string) => (
        <>
            {label}
            <span className="visually-hidden">: {event.name}</span>
        </>
    );
    return (
        <div className="d-flex flex-wrap justify-content-end gap-1">
            {event.can_edit && !retired && (
                <Link to={`/events/${event.id}/edit`} className="btn btn-sm btn-outline-primary">
                    <i className="bi bi-pencil me-1" aria-hidden="true" />
                    {named(t("search.edit"))}
                </Link>
            )}
            {retired && mayReactivate && (
                <Button size="sm" variant="outline-primary" onClick={() => run(event, "reactivate")} disabled={busy}>
                    <i className="bi bi-arrow-counterclockwise me-1" aria-hidden="true" />
                    {named(t("edit.manage.reactivate"))}
                </Button>
            )}
            {event.can_edit && !retired && (
                <Button size="sm" variant="outline-warning" onClick={() => run(event, "archive")} disabled={busy}>
                    <i className="bi bi-archive me-1" aria-hidden="true" />
                    {named(t("search.archive"))}
                </Button>
            )}
            {event.can_delete && event.status !== EventStatus.DELETED && (
                <Button size="sm" variant="outline-danger" onClick={() => run(event, "delete")} disabled={busy}>
                    <i className="bi bi-trash me-1" aria-hidden="true" />
                    {named(t("search.delete"))}
                </Button>
            )}
        </div>
    );
}

function Results({ criteria }: { criteria: EventSearchType }) {
    const { t } = useTranslation("events");
    const query = useEventSearchQuery(criteria);
    const { run, dialog, busy } = useEventAction({
        onError: (error) => toast.error(errorDetail(error) ?? t("edit.manage.failed")),
    });
    if (query.isLoading) return <LoadingIndicator />;
    if (query.isError) return <Alert variant="danger">{errorDetail(query.error) ?? t("search.failed")}</Alert>;
    const events = query.data ?? [];
    return (
        <section aria-label={t("search.results")}>
            <p role="status" className="text-body-secondary">
                {t("search.found", { count: events.length })}
            </p>
            {events.length > 0 && (
                <Table responsive hover className="align-middle">
                    <thead>
                        <tr>
                            <th scope="col">{t("form.name")}</th>
                            <th scope="col">{t("search.date")}</th>
                            <th scope="col">{t("form.location")}</th>
                            <th scope="col">{t("form.status")}</th>
                            <th scope="col">{t("filter.category")}</th>
                            <th scope="col">
                                <span className="visually-hidden">{t("search.actions")}</span>
                            </th>
                        </tr>
                    </thead>
                    <tbody>
                        {events.map((event) => (
                            <tr key={event.id}>
                                <td>
                                    {event.status === EventStatus.DELETED ? (
                                        event.name
                                    ) : (
                                        <Link to={`/events/${event.id}`}>{event.name}</Link>
                                    )}
                                </td>
                                <td className="text-nowrap">{formattedDateRange(event.start, event.end)}</td>
                                <td>{event.location.name}</td>
                                <td>
                                    <EventStatusBadge status={event.status} />
                                </td>
                                <td>{event.categories.join(", ")}</td>
                                <td>
                                    <Actions event={event} run={run} busy={busy} />
                                </td>
                            </tr>
                        ))}
                    </tbody>
                </Table>
            )}
            {dialog}
        </section>
    );
}

/**
 * The search of all events, whatever their status. Nothing is listed until
 * the first search; criteria left empty are ignored.
 */
function EventSearch() {
    // Kept in the URL: going back from an event shows the results as they were left.
    const [{ searched, ...criteria }, setCriteria] = useFilterParams<EventSearchType & { searched: string }>({
        ...NO_CRITERIA,
        searched: "",
    });
    return (
        <>
            <SearchForm initial={criteria} onSearch={(next) => setCriteria({ ...next, searched: "1" })} />
            {searched && <Results criteria={criteria} />}
        </>
    );
}

export default EventSearch;
