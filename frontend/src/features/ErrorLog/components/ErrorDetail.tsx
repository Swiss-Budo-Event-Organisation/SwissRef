import { Alert, Button, Card } from "react-bootstrap";
import { useTranslation } from "react-i18next";
import { toast } from "react-toastify";
import LoadError from "../../../components/LoadError";
import LoadingIndicator from "../../../components/LoadingIndicator";
import { useCanViewErrors } from "../../../hooks/usePermissions";
import { errorMessages, httpStatus } from "../../../lib/errors";
import { formatDateTime } from "../../../lib/helper";
import { useRecordTitle } from "../../../layouts/usePageTitle";
import { useErrorQuery, useMarkReadMutation } from "../hooks/useErrorLogQueries";
import { ReadBadge } from "./ErrorLog";

function Block({ title, children }: { title: string; children: string }) {
    return (
        <section className="mt-4">
            <h3 className="h6">{title}</h3>
            <pre className="bg-body-tertiary border rounded p-3 small mb-0 text-wrap text-break">{children}</pre>
        </section>
    );
}

/** One error in full, with its payload and stack, and the button to mark it as read. */
function ErrorDetailView({ pk }: { pk: number }) {
    const { t } = useTranslation("errorLog");
    const query = useErrorQuery(pk);
    const mark = useMarkReadMutation(pk);
    useRecordTitle(query.data ? `${query.data.method} ${query.data.endpoint}` : undefined);
    if (query.isPending) return <LoadingIndicator />;
    if (query.isError) {
        if (httpStatus(query.error) === 404) return <Alert variant="warning">{t("detail.notFound")}</Alert>;
        return (
            <LoadError
                message={errorMessages(query.error, t("detail.loadFailed")).join(" ")}
                onRetry={() => query.refetch()}
            />
        );
    }
    const error = query.data;
    const markRead = () =>
        mark.mutate(undefined, {
            onSuccess: () => toast.success(t("detail.marked")),
            onError: (e) => toast.error(httpStatus(e) === 409 ? t("detail.alreadyRead") : t("detail.markFailed")),
        });
    return (
        <Card as="section" className="shadow-sm" aria-labelledby="error-title">
            <Card.Header className="d-flex flex-wrap align-items-center gap-2">
                <Card.Title as="h2" id="error-title" className="fs-6 mb-0 me-auto text-break">
                    {error.error_type}
                </Card.Title>
                <ReadBadge error={error} />
            </Card.Header>
            <Card.Body>
                <dl className="row mb-0">
                    <dt className="col-sm-3">{t("detail.time")}</dt>
                    <dd className="col-sm-9">{formatDateTime(error.occurred_at)}</dd>
                    <dt className="col-sm-3">{t("detail.endpoint")}</dt>
                    <dd className="col-sm-9">
                        <code className="text-break">
                            {error.method} {error.endpoint}
                        </code>
                    </dd>
                    <dt className="col-sm-3">{t("detail.user")}</dt>
                    <dd className="col-sm-9">{error.user?.repr ?? t("list.noUser")}</dd>
                    <dt className="col-sm-3">{t("detail.read")}</dt>
                    <dd className="col-sm-9 mb-0">
                        {error.read_at ? (
                            t("detail.readBy", {
                                user: error.read_by?.repr ?? t("list.noUser"),
                                time: formatDateTime(error.read_at),
                            })
                        ) : (
                            <Button size="sm" variant="primary" disabled={mark.isPending} onClick={markRead}>
                                <i className="bi bi-check2 me-1" aria-hidden="true" />
                                {t("detail.markRead")}
                            </Button>
                        )}
                    </dd>
                </dl>
                {error.message && <Block title={t("detail.message")}>{error.message}</Block>}
                <Block title={t("detail.payload")}>
                    {error.payload ? JSON.stringify(error.payload, null, 2) : t("detail.noPayload")}
                </Block>
                <Block title={t("detail.stack")}>{error.error_stack || t("detail.noStack")}</Block>
            </Card.Body>
        </Card>
    );
}

/** The error of the page, for staff members only. */
function ErrorDetail({ pk }: { pk: number }) {
    const { t } = useTranslation("errorLog");
    const canViewErrors = useCanViewErrors();
    if (canViewErrors === undefined) return <LoadingIndicator />;
    if (!canViewErrors) return <Alert variant="warning">{t("forbidden")}</Alert>;
    return <ErrorDetailView pk={pk} />;
}

export default ErrorDetail;
