import { useMemo, useState } from "react";
import { Alert, Button, Col, Form, Row, Table } from "react-bootstrap";
import { useTranslation } from "react-i18next";
import { Link } from "react-router-dom";
import LoadingIndicator from "../../../components/LoadingIndicator";
import { useDebounce } from "../../../hooks/useDebounce";
import { errorMessages } from "../../../lib/errors";
import { formatDate } from "../../../lib/helper";
import { useGradePagesQuery } from "../hooks/useGradeQueries";
import {
    GradeFilter,
    GradeKind,
    GradeValue,
    gradeDay,
    isEmptyGradeFilter,
    matchesGradeFilter,
    MIN_SHOWN_GRADES,
    NO_GRADE_FILTER,
} from "../utils/GradeList";

/**
 * All grades, the latest first, with who got them, for what and who entered
 * them. The filter narrows them down. The list is read only: grades are
 * entered with the attendance of an event, or with an exam.
 */
function GradeList() {
    const { t } = useTranslation(["grades", "common"]);
    const [filter, setFilter] = useState<GradeFilter>(NO_GRADE_FILTER);
    const search = useDebounce(filter.search, "", 400);
    const applied = useMemo(() => ({ ...filter, search }), [filter, search]);
    const set = (changes: Partial<GradeFilter>) => setFilter((current) => ({ ...current, ...changes }));
    // The latest grades are loaded once and filtered here. Only when this
    // leaves hardly any, the server is asked for the matching grades too.
    const all = useGradePagesQuery(NO_GRADE_FILTER);
    const allPages = all.data?.pages;
    const loaded = useMemo(() => allPages?.flatMap((page) => page.results) ?? [], [allPages]);
    const local = useMemo(() => loaded.filter((grade) => matchesGradeFilter(grade, filter)), [loaded, filter]);
    const filtered = !isEmptyGradeFilter(filter);
    const lookUp = filtered && !all.isPending && !all.isError && local.length < MIN_SHOWN_GRADES;
    const remote = useGradePagesQuery(applied, lookUp);
    // The server's answer replaces the local one once it is there.
    const useRemote = lookUp && remote.data != null;
    const query = useRemote ? remote : all;
    const pages = query.data?.pages;
    const grades = useMemo(
        () => (useRemote ? (pages?.flatMap((page) => page.results) ?? []) : local),
        [useRemote, pages, local],
    );
    const total = useRemote ? (pages?.[0]?.count ?? 0) : filtered ? local.length : (pages?.[0]?.count ?? 0);

    let content;
    if (all.isPending) {
        content = <LoadingIndicator />;
    } else if (all.isError) {
        content = (
            <Alert variant="danger" className="d-flex flex-wrap align-items-center gap-2">
                <span className="me-auto">{errorMessages(all.error, t("list.loadFailed")).join(" ")}</span>
                <Button variant="outline-danger" size="sm" onClick={() => all.refetch()}>
                    {t("common:actions.tryAgain")}
                </Button>
            </Alert>
        );
    } else if (grades.length === 0) {
        content = (
            <p className="text-body-secondary" role="status">
                {isEmptyGradeFilter(applied) ? t("list.empty") : t("list.noMatch")}
            </p>
        );
    } else {
        content = (
            <>
                <p className="small text-body-secondary" role="status">
                    {t("list.found", { count: total })}
                </p>
                <Table responsive hover className="align-middle">
                    <thead>
                        <tr>
                            <th scope="col">{t("list.columns.date")}</th>
                            <th scope="col">{t("list.columns.referee")}</th>
                            <th scope="col">{t("list.columns.event")}</th>
                            <th scope="col">{t("list.columns.grade")}</th>
                            <th scope="col">{t("list.columns.enteredBy")}</th>
                        </tr>
                    </thead>
                    <tbody>
                        {grades.map((grade) => {
                            const date = gradeDay(grade);
                            return (
                                <tr key={grade.id} className="position-relative">
                                    <td className="text-nowrap">
                                        <Link
                                            to={`/grades/${grade.id}`}
                                            className="stretched-link text-reset text-decoration-none"
                                        >
                                            {date ? formatDate(new Date(date)) : t("list.noDate")}
                                        </Link>
                                    </td>
                                    <td>{grade.referee_name}</td>
                                    <td>
                                        {grade.event != null ? (
                                            <Link
                                                to={`/events/${grade.event}`}
                                                className="position-relative"
                                                style={{ zIndex: 2 }}
                                            >
                                                {grade.event_name}
                                            </Link>
                                        ) : (
                                            <span className="text-body-secondary">
                                                <i className="bi bi-mortarboard me-1" aria-hidden="true" />
                                                {grade.examinations.map((exam) => exam.license_name).join(", ") ||
                                                    t("list.exam")}
                                            </span>
                                        )}
                                    </td>
                                    <td>{grade.grade ?? "–"}</td>
                                    <td>{grade.entered_by_name ?? "–"}</td>
                                </tr>
                            );
                        })}
                    </tbody>
                </Table>
                <div className="d-flex flex-column align-items-center gap-1 mt-3">
                    <span className="small text-body-secondary">
                        {t("list.loaded", { loaded: grades.length, count: total })}
                    </span>
                    {/* A disabled button shows no hover text, so the wrapper does. */}
                    <span className="d-inline-block" title={query.hasNextPage ? undefined : t("list.noMore")}>
                        <Button
                            variant="outline-primary"
                            onClick={() => query.fetchNextPage()}
                            disabled={!query.hasNextPage || query.isFetchingNextPage}
                        >
                            {query.isFetchingNextPage ? t("common:loading") : t("list.loadOlder")}
                        </Button>
                    </span>
                </div>
            </>
        );
    }

    return (
        <>
            <Form
                onSubmit={(e) => e.preventDefault()}
                role="search"
                aria-label={t("list.filter.title")}
                className="mb-3"
            >
                <Row className="g-2">
                    <Form.Group as={Col} md={6} lg={4} controlId="grade-search">
                        <Form.Label className="small mb-1">{t("list.filter.search")}</Form.Label>
                        <Form.Control
                            type="search"
                            placeholder={t("list.filter.searchPlaceholder")}
                            value={filter.search}
                            onChange={(e) => set({ search: e.target.value.trimStart() })}
                        />
                    </Form.Group>
                    <Form.Group as={Col} md={3} lg={2} controlId="grade-kind">
                        <Form.Label className="small mb-1">{t("list.filter.kind")}</Form.Label>
                        <Form.Select value={filter.kind} onChange={(e) => set({ kind: e.target.value as GradeKind })}>
                            <option value="">{t("list.filter.anyKind")}</option>
                            <option value="event">{t("list.filter.event")}</option>
                            <option value="exam">{t("list.filter.exam")}</option>
                        </Form.Select>
                    </Form.Group>
                    <Form.Group as={Col} md={3} lg={2} controlId="grade-has-value">
                        <Form.Label className="small mb-1">{t("list.filter.hasValue")}</Form.Label>
                        <Form.Select
                            value={filter.has_value}
                            onChange={(e) => set({ has_value: e.target.value as GradeValue })}
                        >
                            <option value="">{t("list.filter.anyValue")}</option>
                            <option value="yes">{t("list.filter.withGrade")}</option>
                            <option value="no">{t("list.filter.notesOnly")}</option>
                        </Form.Select>
                    </Form.Group>
                    <Form.Group as={Col} md={6} lg={2} controlId="grade-date-after">
                        <Form.Label className="small mb-1">{t("list.filter.dateAfter")}</Form.Label>
                        <Form.Control
                            type="date"
                            value={filter.date_after}
                            max={filter.date_before || undefined}
                            onChange={(e) => set({ date_after: e.target.value })}
                        />
                    </Form.Group>
                    <Form.Group as={Col} md={6} lg={2} controlId="grade-date-before">
                        <Form.Label className="small mb-1">{t("list.filter.dateBefore")}</Form.Label>
                        <Form.Control
                            type="date"
                            value={filter.date_before}
                            min={filter.date_after || undefined}
                            onChange={(e) => set({ date_before: e.target.value })}
                        />
                    </Form.Group>
                    <Col xs="auto" className="d-flex align-items-end">
                        <Button
                            variant="outline-secondary"
                            onClick={() => setFilter(NO_GRADE_FILTER)}
                            disabled={isEmptyGradeFilter(filter)}
                        >
                            {t("list.filter.reset")}
                        </Button>
                    </Col>
                </Row>
            </Form>
            {content}
        </>
    );
}

export default GradeList;
