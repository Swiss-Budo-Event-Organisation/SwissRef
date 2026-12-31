import DateField from "../../../components/DateField";
import { type ChangeEvent, useEffect, useState } from "react";
import { Badge, Button, Col, Form, Table } from "react-bootstrap";
import { useTranslation } from "react-i18next";
import { toast } from "react-toastify";
import LoadError from "../../../components/LoadError";
import LoadingIndicator from "../../../components/LoadingIndicator";
import { useCanManageTasks } from "../../../hooks/usePermissions";
import { formatDateTime } from "../../../lib/helper";
import { useRunNowMutation, useRunsQuery, useSchedulesQuery, useSetEnabledMutation } from "../hooks/useWorkerQueries";
import { NO_RUN_FILTER, type RunFilter, type RunStatus, type Schedule, STATUSES, type TaskRun } from "../utils/Worker";
import RestrictedPage from "../../../components/RestrictedPage";

const STATUS_VARIANTS: Record<RunStatus, string> = {
    PENDING: "secondary",
    STARTED: "info",
    RETRY: "warning",
    SUCCESS: "success",
    FAILURE: "danger",
    REVOKED: "dark",
};

function StatusBadge({ status }: { status: string }) {
    const { t } = useTranslation("worker");
    const known = (STATUSES as readonly string[]).includes(status);
    const variant = known ? STATUS_VARIANTS[status as RunStatus] : "secondary";
    return (
        <Badge bg={variant} text={variant === "info" || variant === "warning" ? "dark" : undefined}>
            {known ? t(`status.${status as RunStatus}`) : status}
        </Badge>
    );
}

function ScheduleRow({ schedule }: { schedule: Schedule }) {
    const { t } = useTranslation("worker");
    const failed = () => toast.error(t("schedules.failed", { name: schedule.name }));
    const toggle = useSetEnabledMutation(schedule.id, failed);
    const run = useRunNowMutation(schedule.id, {
        onSuccess: () => toast.success(t("schedules.queued", { name: schedule.name })),
        onError: failed,
    });
    return (
        <tr>
            <td>
                <div className="fw-semibold">{schedule.name}</div>
                <code className="small text-break">{schedule.task}</code>
            </td>
            <td>{schedule.schedule}</td>
            <td>{schedule.last_run_at ? formatDateTime(schedule.last_run_at) : t("schedules.never")}</td>
            <td>
                <Form.Check
                    type="switch"
                    id={`schedule-${schedule.id}`}
                    label={schedule.enabled ? t("schedules.on") : t("schedules.off")}
                    aria-label={t("schedules.toggle", { name: schedule.name })}
                    checked={schedule.enabled}
                    disabled={toggle.isPending}
                    onChange={(e) => toggle.mutate(e.target.checked)}
                />
            </td>
            <td className="text-end">
                <Button
                    size="sm"
                    variant="outline-primary"
                    disabled={run.isPending}
                    onClick={() => run.mutate()}
                    aria-label={t("schedules.runName", { name: schedule.name })}
                >
                    <i className="bi bi-play-fill me-1" aria-hidden="true" />
                    {t("schedules.run")}
                </Button>
            </td>
        </tr>
    );
}

/** The periodic tasks of the worker: when they run, switching them on or off, and running one now. */
function Schedules() {
    const { t } = useTranslation("worker");
    const query = useSchedulesQuery(true);
    return (
        <section>
            {query.isLoading && <LoadingIndicator />}
            {query.isError && <LoadError message={t("schedules.loadFailed")} onRetry={() => query.refetch()} />}
            {query.data?.length === 0 && <p>{t("schedules.none")}</p>}
            {query.data && query.data.length > 0 && (
                <Table responsive hover className="align-middle">
                    <caption className="visually-hidden">{t("schedules.title")}</caption>
                    <thead>
                        <tr>
                            <th scope="col">{t("schedules.task")}</th>
                            <th scope="col">{t("schedules.when")}</th>
                            <th scope="col">{t("schedules.last")}</th>
                            <th scope="col">{t("schedules.state")}</th>
                            <th scope="col">
                                <span className="visually-hidden">{t("schedules.actions")}</span>
                            </th>
                        </tr>
                    </thead>
                    <tbody>
                        {query.data.map((schedule) => (
                            <ScheduleRow key={schedule.id} schedule={schedule} />
                        ))}
                    </tbody>
                </Table>
            )}
        </section>
    );
}

function RunRow({ run }: { run: TaskRun }) {
    const { t } = useTranslation("worker");
    const details = run.traceback || run.result;
    return (
        <tr>
            <td>
                <div className="text-break">{run.task_name || run.task_id}</div>
                {details && (
                    <details className="small">
                        <summary>{run.traceback ? t("runs.traceback") : t("runs.result")}</summary>
                        <pre className="mb-0 text-wrap">{details}</pre>
                    </details>
                )}
            </td>
            <td>
                <StatusBadge status={run.status} />
            </td>
            <td>{formatDateTime(run.date_created)}</td>
            <td>{run.date_done ? formatDateTime(run.date_done) : "–"}</td>
        </tr>
    );
}

/** The runs of the tasks, newest first. */
function Runs() {
    const { t } = useTranslation("worker");
    const [filter, setFilter] = useState<RunFilter>(NO_RUN_FILTER);
    // The search is sent once typing pauses, not with every key.
    const [search, setSearch] = useState("");
    useEffect(() => {
        const timer = setTimeout(() => setFilter((f) => (f.search === search ? f : { ...f, search })), 300);
        return () => clearTimeout(timer);
    }, [search]);
    const query = useRunsQuery(filter, true);
    const runs = query.data?.pages.flatMap((page) => page.results) ?? [];
    const set = (name: "status") => (e: ChangeEvent<{ value: string }>) =>
        setFilter((f) => ({ ...f, [name]: e.target.value }));
    const filtered = JSON.stringify(filter) !== JSON.stringify(NO_RUN_FILTER) || search !== "";
    return (
        <section>
            <Form className="row g-2 align-items-end mb-3" role="search" onSubmit={(e) => e.preventDefault()}>
                <Col xs={12} md>
                    <Form.Label htmlFor="run-search" className="small mb-0">
                        {t("runs.search")}
                    </Form.Label>
                    <Form.Control
                        id="run-search"
                        size="sm"
                        type="search"
                        value={search}
                        placeholder={t("runs.searchPlaceholder")}
                        onChange={(e) => setSearch(e.target.value)}
                    />
                </Col>
                <Col xs={12} md>
                    <Form.Label htmlFor="run-status" className="small mb-0">
                        {t("runs.status")}
                    </Form.Label>
                    <Form.Select id="run-status" size="sm" value={filter.status} onChange={set("status")}>
                        <option value="">{t("runs.anyStatus")}</option>
                        {STATUSES.map((s) => (
                            <option key={s} value={s}>
                                {t(`status.${s}`)}
                            </option>
                        ))}
                    </Form.Select>
                </Col>
                <Col xs={6} md>
                    <Form.Label htmlFor="run-since" className="small mb-0">
                        {t("runs.since")}
                    </Form.Label>
                    <DateField
                        id="run-since"
                        size="sm"
                        onlyDays
                        value={filter.since}
                        onChange={(since) => setFilter((f) => ({ ...f, since }))}
                    />
                </Col>
                <Col xs={6} md>
                    <Form.Label htmlFor="run-until" className="small mb-0">
                        {t("runs.until")}
                    </Form.Label>
                    <DateField
                        id="run-until"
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
                            setSearch("");
                            setFilter(NO_RUN_FILTER);
                        }}
                    >
                        {t("runs.reset")}
                    </Button>
                </Col>
            </Form>
            {query.isLoading && <LoadingIndicator />}
            {query.isError && <LoadError message={t("runs.loadFailed")} onRetry={() => query.refetch()} />}
            {query.data && runs.length === 0 && <p>{filtered ? t("runs.noneFiltered") : t("runs.none")}</p>}
            {runs.length > 0 && (
                <Table responsive hover className="align-middle">
                    <caption className="visually-hidden">{t("runs.title")}</caption>
                    <thead>
                        <tr>
                            <th scope="col">{t("runs.task")}</th>
                            <th scope="col">{t("runs.state")}</th>
                            <th scope="col">{t("runs.queued")}</th>
                            <th scope="col">{t("runs.done")}</th>
                        </tr>
                    </thead>
                    <tbody>
                        {runs.map((run) => (
                            <RunRow key={run.id} run={run} />
                        ))}
                    </tbody>
                </Table>
            )}
            {query.hasNextPage && (
                <Button
                    variant="outline-secondary"
                    disabled={query.isFetchingNextPage}
                    onClick={() => query.fetchNextPage()}
                >
                    {query.isFetchingNextPage ? t("runs.loadingMore") : t("runs.showMore")}
                </Button>
            )}
        </section>
    );
}

/** The periodic tasks, for staff members. */
export function WorkerSchedules() {
    const { t } = useTranslation("worker");
    const canManageTasks = useCanManageTasks();
    return (
        <RestrictedPage
            allowed={canManageTasks}
            title={t("schedules.title")}
            intro={t("schedules.intro")}
            forbidden={t("forbidden")}
        >
            <Schedules />
        </RestrictedPage>
    );
}

/** The history of the task runs, for staff members. */
export function WorkerHistory() {
    const { t } = useTranslation("worker");
    const canManageTasks = useCanManageTasks();
    return (
        <RestrictedPage
            allowed={canManageTasks}
            title={t("runs.title")}
            intro={t("runs.intro")}
            forbidden={t("forbidden")}
        >
            <Runs />
        </RestrictedPage>
    );
}
