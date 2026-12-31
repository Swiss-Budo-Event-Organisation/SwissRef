import DateField from "../../../components/DateField";
import { useEffect, useState } from "react";
import { Badge, Button, Col, Form, Table } from "react-bootstrap";
import { useTranslation } from "react-i18next";
import { Link } from "react-router-dom";
import LoadError from "../../../components/LoadError";
import LoadingIndicator from "../../../components/LoadingIndicator";
import { useCanViewErrors } from "../../../hooks/usePermissions";
import { formatDateTime } from "../../../lib/helper";
import { useErrorsQuery } from "../hooks/useErrorLogQueries";
import {
    type ErrorEntry,
    type ErrorFilter,
    isFiltered,
    matches,
    mergeErrors,
    MIN_SHOWN,
    NO_ERROR_FILTER,
    type ReadStatus,
} from "../utils/ErrorLog";
import RestrictedPage from "../../../components/RestrictedPage";

/** Whether an error has not been marked as read yet. */
export function ReadBadge({ error }: { error: ErrorEntry }) {
    const { t } = useTranslation("errorLog");
    return error.read_at ? (
        <Badge bg="secondary">{t("status.read")}</Badge>
    ) : (
        <Badge bg="danger">{t("status.unread")}</Badge>
    );
}

function ErrorRow({ error }: { error: ErrorEntry }) {
    const { t } = useTranslation("errorLog");
    return (
        <tr className={error.read_at ? undefined : "fw-semibold"}>
            <td className="text-nowrap">
                <Link
                    to={`/errors/${error.id}`}
                    aria-label={t("list.open", { time: formatDateTime(error.occurred_at) })}
                >
                    {formatDateTime(error.occurred_at)}
                </Link>
            </td>
            <td>
                <code className="text-break">
                    {error.method} {error.endpoint}
                </code>
                <div className="small text-body-secondary text-break fw-normal">
                    {error.error_type}
                    {error.summary ? `: ${error.summary}` : ""}
                </div>
            </td>
            <td>{error.user?.repr ?? t("list.noUser")}</td>
            <td>
                <ReadBadge error={error} />
            </td>
        </tr>
    );
}

/**
 * The recorded errors, newest first. The pages loaded are filtered in the
 * browser at once; when fewer than MIN_SHOWN errors pass, the server is asked
 * for those that match in the background and they are added when they arrive.
 */
function Errors() {
    const { t } = useTranslation("errorLog");
    const [filter, setFilter] = useState<ErrorFilter>(NO_ERROR_FILTER);
    // The server is asked once typing pauses, not with every key.
    const [asked, setAsked] = useState<ErrorFilter>(NO_ERROR_FILTER);
    useEffect(() => {
        const timer = setTimeout(() => setAsked(filter), 300);
        return () => clearTimeout(timer);
    }, [filter]);
    // The filter the user asked for more with; asking again for another filter starts afresh.
    const [moreFor, setMoreFor] = useState<ErrorFilter | null>(null);
    const wantMore = moreFor === asked;

    const all = useErrorsQuery(NO_ERROR_FILTER, true);
    const loaded = all.data?.pages.flatMap((page) => page.results) ?? [];
    const filtered = isFiltered(filter);
    const localCount = loaded.filter((error) => matches(error, filter)).length;
    const searching = filtered && all.hasNextPage === true && (wantMore || localCount < MIN_SHOWN) && isFiltered(asked);
    const background = useErrorsQuery(asked, searching);
    const fromServer = background.data?.pages.flatMap((page) => page.results) ?? [];
    const shown = mergeErrors(loaded, fromServer).filter((error) => matches(error, filter));
    const hasMore = filtered && background.data ? background.hasNextPage : all.hasNextPage;
    const loadingMore = all.isFetchingNextPage || background.isFetchingNextPage || background.isFetching;

    const loadMore = () => {
        if (filtered && background.data) background.fetchNextPage();
        else if (filtered) setMoreFor(asked);
        else all.fetchNextPage();
    };
    return (
        <section>
            <Form className="row g-2 align-items-end mb-3" role="search" onSubmit={(e) => e.preventDefault()}>
                <Col xs={12} md>
                    <Form.Label htmlFor="error-search" className="small mb-0">
                        {t("filter.search")}
                    </Form.Label>
                    <Form.Control
                        id="error-search"
                        size="sm"
                        type="search"
                        value={filter.search}
                        placeholder={t("filter.searchPlaceholder")}
                        onChange={(e) => setFilter((f) => ({ ...f, search: e.target.value }))}
                    />
                </Col>
                <Col xs={12} md>
                    <Form.Label htmlFor="error-status" className="small mb-0">
                        {t("filter.status")}
                    </Form.Label>
                    <Form.Select
                        id="error-status"
                        size="sm"
                        value={filter.status}
                        onChange={(e) => setFilter((f) => ({ ...f, status: e.target.value as ReadStatus }))}
                    >
                        <option value="">{t("filter.anyStatus")}</option>
                        <option value="unread">{t("status.unread")}</option>
                        <option value="read">{t("status.read")}</option>
                    </Form.Select>
                </Col>
                <Col xs={6} md>
                    <Form.Label htmlFor="error-since" className="small mb-0">
                        {t("filter.since")}
                    </Form.Label>
                    <DateField
                        id="error-since"
                        size="sm"
                        onlyDays
                        value={filter.since}
                        onChange={(since) => setFilter((f) => ({ ...f, since }))}
                    />
                </Col>
                <Col xs={6} md>
                    <Form.Label htmlFor="error-until" className="small mb-0">
                        {t("filter.until")}
                    </Form.Label>
                    <DateField
                        id="error-until"
                        size="sm"
                        onlyDays
                        value={filter.until}
                        onChange={(until) => setFilter((f) => ({ ...f, until }))}
                    />
                </Col>
                <Col xs="auto">
                    <Button
                        variant="outline-secondary"
                        size="sm"
                        disabled={!filtered}
                        onClick={() => {
                            setFilter(NO_ERROR_FILTER);
                            setAsked(NO_ERROR_FILTER);
                        }}
                    >
                        {t("filter.reset")}
                    </Button>
                </Col>
            </Form>
            {all.isLoading && <LoadingIndicator />}
            {all.isError && <LoadError message={t("list.loadFailed")} onRetry={() => all.refetch()} />}
            {all.data && shown.length === 0 && !searching && !hasMore && (
                <p>{filtered ? t("list.noneFiltered") : t("list.none")}</p>
            )}
            {shown.length > 0 && (
                <Table responsive hover className="align-middle">
                    <caption className="visually-hidden">{t("list.title")}</caption>
                    <thead>
                        <tr>
                            <th scope="col">{t("list.time")}</th>
                            <th scope="col">{t("list.endpoint")}</th>
                            <th scope="col">{t("list.user")}</th>
                            <th scope="col">{t("list.state")}</th>
                        </tr>
                    </thead>
                    <tbody>
                        {shown.map((error) => (
                            <ErrorRow key={error.id} error={error} />
                        ))}
                    </tbody>
                </Table>
            )}
            <div role="status" className="small text-body-secondary mb-2">
                {searching && background.isFetching ? t("list.searching") : ""}
            </div>
            {hasMore && (
                <Button variant="outline-secondary" disabled={loadingMore} onClick={loadMore}>
                    {loadingMore ? t("list.loadingMore") : t("list.showMore")}
                </Button>
            )}
        </section>
    );
}

/** The error log, for staff members. */
export function ErrorLog() {
    const { t } = useTranslation("errorLog");
    const canViewErrors = useCanViewErrors();
    return (
        <RestrictedPage
            allowed={canViewErrors}
            title={t("list.title")}
            intro={t("list.intro")}
            forbidden={t("forbidden")}
        >
            <Errors />
        </RestrictedPage>
    );
}
