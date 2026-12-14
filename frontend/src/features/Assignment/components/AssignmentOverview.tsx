import { Alert, Badge, Table } from "react-bootstrap";
import { useTranslation } from "react-i18next";
import { Link, Navigate, useSearchParams } from "react-router-dom";
import QueryStatus from "../../../components/QueryStatus";
import { extractDay, formatTimeRange } from "../../../lib/helper";
import { useAssignmentQuery } from "../hooks/useAssignmentQueries";
import { AssignmentCompetition, fill, invitationState, parseIds } from "../utils/Assignment";

/** Step 3: the chosen competitions with their picks and the state of their invitations, each leading to its invitation page. */
function AssignmentOverview() {
    const { t } = useTranslation(["assignment", "common"]);
    const [params] = useSearchParams();
    const ids = parseIds(params.get("competitions"));
    const query = useAssignmentQuery(ids, [], []);
    if (ids.length === 0) return <Navigate to="/assignment" replace />;
    const title = t("common:titles.assignmentOverview");

    return (
        <QueryStatus query={query} title={title} loadError={t("grid.loadFailed")} forbidden={t("grid.forbidden")}>
            {(data) => {
                const open = data.competitions.filter((c) => invitationState(c) !== "sent");
                return (
                    <div className="mb-5">
                        <h1 className="mb-1">{title}</h1>
                        <p className="text-body-secondary">{t("overview.intro")}</p>
                        <Table responsive className="align-middle">
                            <caption className="visually-hidden">{t("overview.caption")}</caption>
                            <thead>
                                <tr>
                                    <th scope="col">{t("overview.competition")}</th>
                                    <th scope="col">{t("overview.picked")}</th>
                                    <th scope="col">{t("overview.invitation")}</th>
                                    <th scope="col">
                                        <span className="visually-hidden">{t("grid.rowActions")}</span>
                                    </th>
                                </tr>
                            </thead>
                            <tbody>
                                {data.competitions.map((c) => (
                                    <Row key={c.id} competition={c} />
                                ))}
                            </tbody>
                        </Table>
                        <Alert variant={open.length ? "info" : "success"} role="status">
                            {open.length ? t("overview.open", { count: open.length }) : t("overview.allSent")}
                        </Alert>
                        <div className="d-flex gap-2">
                            <Link
                                to={`/assignment/grid?competitions=${ids.join(",")}`}
                                className="btn btn-outline-secondary"
                            >
                                {t("overview.backToGrid")}
                            </Link>
                            <Link to="/assignment" className="btn btn-outline-secondary">
                                {t("overview.other")}
                            </Link>
                        </div>
                    </div>
                );
            }}
        </QueryStatus>
    );
}

function Row({ competition: c }: { competition: AssignmentCompetition }) {
    const { t } = useTranslation("assignment");
    const state = invitationState(c);
    const name = c.categories.join(", ") || c.event_name;
    const fillState = fill(c, c.picked);
    const variant = { open: "warning", full: "success", over: "danger", unknown: "secondary" }[fillState];
    const action = { none: "prepare", draft: "continue", changed: "continue", sent: "view" }[state] as
        "prepare" | "continue" | "view";
    return (
        <tr>
            <th scope="row" className="fw-normal">
                <div className="fw-semibold">{name}</div>
                <div className="small text-body-secondary">
                    {c.event_name}, {c.location}, {extractDay(c.start)} {formatTimeRange(c.start, c.end)}
                </div>
            </th>
            <td>
                <Badge bg={variant} text={variant === "warning" ? "dark" : undefined}>
                    {c.needed === null
                        ? t("grid.picked", { picked: c.picked })
                        : t("grid.pickedOf", { picked: c.picked, needed: c.needed })}
                </Badge>
            </td>
            <td>
                <i
                    className={`bi me-1 ${state === "sent" ? "bi-check2-circle text-success" : "bi-hourglass-split text-body-secondary"}`}
                    aria-hidden="true"
                />
                {t(`overview.state.${state}`, { date: c.sent ? extractDay(c.sent) : "" })}
            </td>
            <td className="text-end">
                <Link
                    to={`/competitions/${c.id}/invitation`}
                    className={`btn btn-sm ${action === "view" ? "btn-outline-secondary" : "btn-primary"}`}
                    aria-label={t(`overview.action.${action}Named`, { name })}
                >
                    {t(`overview.action.${action}`)}
                </Link>
            </td>
        </tr>
    );
}

export default AssignmentOverview;
