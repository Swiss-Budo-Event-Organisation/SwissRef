import { useMemo, useState } from "react";
import { Alert, Button, Col, Form, Row, Table } from "react-bootstrap";
import { useTranslation } from "react-i18next";
import { Link } from "react-router-dom";
import LoadingIndicator from "../../../components/LoadingIndicator";
import MultiSelectDropdown from "../../../components/MultiSelectDropdown";
import { useDebounce } from "../../../hooks/useDebounce";
import { useLicenseQuery } from "../../../hooks/useQueries";
import { errorMessages } from "../../../lib/errors";
import { formatDate } from "../../../lib/helper";
import { useExaminationOptionsQuery, useExaminationsQuery } from "../hooks/useExaminationQueries";
import {
    ExaminationFilter,
    ExaminationResult,
    ExaminationRow,
    isEmptyFilter,
    matchesFilter,
    NO_FILTER,
} from "../utils/Examinations";
import ResultBadge from "./ResultBadge";

/** Below this many matches among the loaded exams, the server is asked for more. */
const FEW = 3;

/**
 * The examinations the user may see, the latest first, with who took them,
 * who examined and the result. The filter narrows them down. Those who may
 * record examinations get a button to do so; the list itself is read only.
 */
function ExaminationList() {
    const { t } = useTranslation(["exams", "common"]);
    const options = useExaminationOptionsQuery();
    const licenses = useLicenseQuery();
    const [filter, setFilter] = useState<ExaminationFilter>(NO_FILTER);
    const search = useDebounce(filter.search, "", 400);
    const applied = useMemo(() => ({ ...filter, search }), [filter, search]);
    const set = (changes: Partial<ExaminationFilter>) => setFilter((current) => ({ ...current, ...changes }));
    const allowed = options.data?.can_view === true;
    const filtered = !isEmptyFilter(filter);
    // The latest exams are loaded once; the filter is applied to them here.
    const query = useExaminationsQuery(NO_FILTER, allowed);
    const loaded = useMemo(() => query.data?.pages.flatMap((page) => page.results) ?? [], [query.data]);
    const local = useMemo(() => loaded.filter((exam) => matchesFilter(exam, filter)), [loaded, filter]);
    const everythingLoaded = query.isSuccess && !query.hasNextPage;
    // Only if the loaded exams hold hardly any match, the server is asked, in the background.
    const synced = search === filter.search;
    const askServer = filtered && synced && query.isSuccess && !everythingLoaded && local.length < FEW;
    const server = useExaminationsQuery(applied, allowed && askServer);
    const serverPages = server.data?.pages;
    const exams = useMemo(() => {
        const found = new Map<number, ExaminationRow>(local.map((exam) => [exam.id, exam]));
        if (filtered && synced)
            serverPages?.forEach((page) => page.results.forEach((exam) => found.set(exam.id, exam)));
        return [...found.values()].sort((a, b) => b.date.localeCompare(a.date) || b.id - a.id);
    }, [local, serverPages, filtered, synced]);
    // The button continues where the exams shown come from.
    const next = filtered && !everythingLoaded ? server : query;
    const nothingMore = filtered
        ? everythingLoaded || (server.isSuccess && !server.hasNextPage)
        : query.isSuccess && !query.hasNextPage;
    const loadMore = () => (filtered && !everythingLoaded && !server.data ? server.refetch() : next.fetchNextPage());
    const total = filtered ? server.data?.pages[0]?.count : query.data?.pages[0]?.count;
    const licenseOptions = useMemo(
        () => (licenses.data ?? []).map((license) => ({ value: license.id, label: license.name })),
        [licenses.data],
    );

    if (options.isPending) return <LoadingIndicator />;
    if (options.isError || !allowed) return <Alert variant="warning">{t("forbidden")}</Alert>;

    let content;
    if (query.isPending) {
        content = <LoadingIndicator />;
    } else if (query.isError) {
        content = (
            <Alert variant="danger" className="d-flex flex-wrap align-items-center gap-2">
                <span className="me-auto">{errorMessages(query.error, t("loadFailed")).join(" ")}</span>
                <Button variant="outline-danger" size="sm" onClick={() => query.refetch()}>
                    {t("common:actions.tryAgain")}
                </Button>
            </Alert>
        );
    } else if (exams.length === 0) {
        content = (
            <p className="text-body-secondary" role="status">
                {server.isFetching ? t("common:loading") : filtered ? t("noMatch") : t("empty")}
            </p>
        );
    } else {
        content = (
            <>
                <p className="small text-body-secondary" role="status">
                    {total != null && total === exams.length
                        ? t("found", { count: total })
                        : t("shown", { count: exams.length })}
                </p>
                <Table responsive hover className="align-middle">
                    <thead>
                        <tr>
                            <th scope="col">{t("columns.date")}</th>
                            <th scope="col">{t("columns.candidate")}</th>
                            <th scope="col">{t("columns.license")}</th>
                            <th scope="col">{t("columns.result")}</th>
                            <th scope="col">{t("columns.grade")}</th>
                            <th scope="col">{t("columns.examiner")}</th>
                            <th scope="col">{t("columns.event")}</th>
                        </tr>
                    </thead>
                    <tbody>
                        {exams.map((exam) => (
                            <tr key={exam.id} className="position-relative">
                                <td className="text-nowrap">
                                    <Link to={`/exams/${exam.id}`} className="stretched-link">
                                        {formatDate(exam.date)}
                                    </Link>
                                </td>
                                <td>{exam.candidate_name}</td>
                                <td>{exam.license_name}</td>
                                <td>
                                    <ResultBadge passed={exam.passed} />
                                </td>
                                <td>{exam.grade_value ?? "–"}</td>
                                <td>{exam.chief_examiner_name ?? "–"}</td>
                                <td>
                                    {exam.event != null ? (
                                        <Link
                                            to={`/events/${exam.event}`}
                                            className="position-relative"
                                            style={{ zIndex: 2 }}
                                        >
                                            {exam.event_name}
                                        </Link>
                                    ) : (
                                        "–"
                                    )}
                                </td>
                            </tr>
                        ))}
                    </tbody>
                </Table>
                <div className="d-flex flex-column align-items-center gap-1 mt-3">
                    {total != null && (
                        <span className="small text-body-secondary">
                            {t("loaded", { loaded: exams.length, count: total })}
                        </span>
                    )}
                    <span title={nothingMore ? t("noMore") : undefined}>
                        <Button
                            variant="outline-primary"
                            onClick={loadMore}
                            disabled={nothingMore || next.isFetchingNextPage || server.isFetching}
                        >
                            {next.isFetchingNextPage ? t("common:loading") : t("loadOlder")}
                        </Button>
                    </span>
                </div>
            </>
        );
    }

    return (
        <>
            {options.data?.can_add && (
                <div className="mb-3">
                    <Link to="/exams/new" className="btn btn-primary">
                        <i className="bi bi-plus-lg me-2" aria-hidden="true" />
                        {t("new")}
                    </Link>
                </div>
            )}
            <Form onSubmit={(e) => e.preventDefault()} role="search" aria-label={t("filter.title")} className="mb-3">
                <Row className="g-2">
                    <Form.Group as={Col} md={6} lg={4} controlId="exam-search">
                        <Form.Label className="small mb-1">{t("filter.search")}</Form.Label>
                        <Form.Control
                            type="search"
                            placeholder={t("filter.searchPlaceholder")}
                            value={filter.search}
                            onChange={(e) => set({ search: e.target.value.trimStart() })}
                        />
                    </Form.Group>
                    <Form.Group as={Col} md={6} lg={4}>
                        <Form.Label className="small mb-1" htmlFor={licenses.data ? "exam-license-filter" : undefined}>
                            {t("filter.license")}
                        </Form.Label>
                        <MultiSelectDropdown
                            id="exam-license-filter"
                            options={licenseOptions}
                            selected={filter.license}
                            onChange={(license) => set({ license })}
                            placeholder={t("filter.anyLicense")}
                            disabled={!licenses.data}
                        />
                    </Form.Group>
                    <Form.Group as={Col} md={4} lg={4} controlId="exam-result">
                        <Form.Label className="small mb-1">{t("filter.result")}</Form.Label>
                        <Form.Select
                            value={filter.result}
                            onChange={(e) => set({ result: e.target.value as ExaminationResult })}
                        >
                            <option value="">{t("filter.anyResult")}</option>
                            <option value="passed">{t("passed")}</option>
                            <option value="failed">{t("failed")}</option>
                        </Form.Select>
                    </Form.Group>
                    <Form.Group as={Col} md={4} lg={4} controlId="exam-date-after">
                        <Form.Label className="small mb-1">{t("filter.dateAfter")}</Form.Label>
                        <Form.Control
                            type="date"
                            value={filter.date_after}
                            max={filter.date_before || undefined}
                            onChange={(e) => set({ date_after: e.target.value })}
                        />
                    </Form.Group>
                    <Form.Group as={Col} md={4} lg={4} controlId="exam-date-before">
                        <Form.Label className="small mb-1">{t("filter.dateBefore")}</Form.Label>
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
                            onClick={() => setFilter(NO_FILTER)}
                            disabled={isEmptyFilter(filter)}
                        >
                            {t("filter.reset")}
                        </Button>
                    </Col>
                </Row>
            </Form>
            {content}
        </>
    );
}

export default ExaminationList;
