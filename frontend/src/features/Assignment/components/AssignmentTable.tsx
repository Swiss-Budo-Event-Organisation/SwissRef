import { ReactNode } from "react";
import { TFunction } from "i18next";
import { Badge, Button, Table } from "react-bootstrap";
import { useTranslation } from "react-i18next";
import { extractDay, formatTimeRange } from "../../../lib/helper";
import {
    AssignmentCompetition,
    AssignmentRow,
    Changes,
    fill,
    isFixed,
    isPicked,
    pickCounts,
    RowWarning,
    rowWarning,
    STATUS,
} from "../utils/Assignment";

type Props = {
    /** The rows shown. */
    rows: AssignmentRow[];
    /** All rows, hidden ones too: their picks count in the totals. */
    allRows: AssignmentRow[];
    competitions: AssignmentCompetition[];
    changes: Changes;
    /** Several events take part: the events' names are shown in the headings. */
    showEvents: boolean;
    onToggle: (row: AssignmentRow, competition: AssignmentCompetition, shift: boolean) => void;
    onHideRow: (referee: number) => void;
    onHideCompetition: (competition: number) => void;
    onRemoveRow: (row: AssignmentRow) => void;
    onWarning: (row: AssignmentRow, warning: RowWarning) => void;
};

const STICKY_HEAD = { position: "sticky", top: 0, zIndex: 2 } as const;
const STICKY_NAME = { position: "sticky", left: 0, zIndex: 1, minWidth: "12rem" } as const;

/** The text in a cell, as it is read by a screen reader too. */
function cellText(
    t: TFunction<"assignment">,
    row: AssignmentRow,
    c: AssignmentCompetition,
    picked: boolean,
): { text: string; sub?: string } {
    const application = row.applications[c.id];
    const invited = row.invited.includes(c.id);
    if (application && isFixed(application.status)) return { text: application.status_display };
    if (picked) {
        return {
            text: invited ? t("cell.invited") : t("cell.picked"),
            sub: application ? t("cell.applied") : t("cell.noApplication"),
        };
    }
    if (invited) return { text: t("cell.removed") };
    if (!application) return { text: "" };
    if (application.status === STATUS.APPLIED) return { text: t("cell.applied") };
    return { text: application.status_display };
}

function AssignmentTable({
    rows,
    allRows,
    competitions,
    changes,
    showEvents,
    onToggle,
    onHideRow,
    onHideCompetition,
    onRemoveRow,
    onWarning,
}: Props) {
    const { t } = useTranslation("assignment");
    const counts = pickCounts(allRows, competitions, changes);
    return (
        <div className="table-responsive" style={{ maxHeight: "75vh" }}>
            <Table bordered size="sm" className="align-middle text-center mb-0" aria-describedby="assignment-help">
                <thead>
                    <tr>
                        <th
                            scope="col"
                            className="text-start bg-body-tertiary"
                            style={{ ...STICKY_HEAD, ...STICKY_NAME, zIndex: 3 }}
                        >
                            {t("grid.referee")}
                        </th>
                        {competitions.map((c) => (
                            <CompetitionHead
                                key={c.id}
                                competition={c}
                                picked={counts.get(c.id) ?? 0}
                                showEvent={showEvents}
                                onHide={() => onHideCompetition(c.id)}
                            />
                        ))}
                        <th scope="col" className="bg-body-tertiary" style={STICKY_HEAD}>
                            <span className="visually-hidden">{t("grid.rowActions")}</span>
                        </th>
                    </tr>
                </thead>
                <tbody>
                    {rows.map((row) => (
                        <Row
                            key={row.referee}
                            row={row}
                            competitions={competitions}
                            changes={changes}
                            onToggle={onToggle}
                            onHide={() => onHideRow(row.referee)}
                            onRemove={() => onRemoveRow(row)}
                            onWarning={onWarning}
                        />
                    ))}
                </tbody>
            </Table>
        </div>
    );
}

function CompetitionHead({
    competition: c,
    picked,
    showEvent,
    onHide,
}: {
    competition: AssignmentCompetition;
    picked: number;
    showEvent: boolean;
    onHide: () => void;
}) {
    const { t } = useTranslation("assignment");
    const state = fill(c, picked);
    const variant = { open: "warning", full: "success", over: "danger", unknown: "secondary" }[state];
    const title = c.categories.length ? c.categories.join(", ") : c.event_name;
    return (
        <th
            scope="col"
            className={c.sent ? "bg-success-subtle" : "bg-body-tertiary"}
            style={{ ...STICKY_HEAD, minWidth: "8.5rem", verticalAlign: "top" }}
        >
            <div className="fw-semibold">{title}</div>
            <div className="small fw-normal text-body-secondary">
                {showEvent && c.categories.length > 0 && <div>{c.event_name}</div>}
                <div>{c.location}</div>
                <div>
                    {extractDay(c.start)} {formatTimeRange(c.start, c.end)}
                </div>
            </div>
            {c.sent && (
                <div className="small fw-semibold text-success-emphasis">
                    <i className="bi bi-check2-circle" aria-hidden="true" />{" "}
                    {t("grid.sent", { date: extractDay(c.sent) })}
                </div>
            )}
            <Badge bg={variant} text={variant === "warning" ? "dark" : undefined} className="my-1">
                {c.needed === null ? t("grid.picked", { picked }) : t("grid.pickedOf", { picked, needed: c.needed })}
            </Badge>
            <div className="small fw-normal text-body-secondary">{t("grid.applied", { count: c.applied })}</div>
            <Button
                variant="link"
                size="sm"
                className="p-0"
                onClick={onHide}
                aria-label={t("grid.hideNamed", { name: title })}
            >
                <i className="bi bi-eye-slash" aria-hidden="true" /> {t("grid.hide")}
            </Button>
        </th>
    );
}

function Row({
    row,
    competitions,
    changes,
    onToggle,
    onHide,
    onRemove,
    onWarning,
}: {
    row: AssignmentRow;
    competitions: AssignmentCompetition[];
    changes: Changes;
    onToggle: Props["onToggle"];
    onHide: () => void;
    onRemove: () => void;
    onWarning: Props["onWarning"];
}) {
    const { t } = useTranslation("assignment");
    const warning = rowWarning(row, competitions, changes);
    const count = competitions.filter((c) => isPicked(row, c.id, changes)).length;
    const tint = warning ? "table-warning" : count === 1 ? "table-success" : "";
    const detail = [row.license?.name, row.place].filter(Boolean).join(" · ");
    return (
        <tr>
            <th scope="row" className={`text-start ${tint}`} style={STICKY_NAME}>
                <div className="d-flex align-items-start justify-content-between gap-2">
                    <div>
                        {row.name}
                        {detail && <div className="small fw-normal text-body-secondary">{detail}</div>}
                    </div>
                    {warning && (
                        <Button
                            variant="outline-warning"
                            size="sm"
                            className="rounded-circle px-2 py-0 fw-bold"
                            title={t("warning.short", { count: warning.picked.length + warning.outside.length })}
                            aria-label={t("warning.open", { name: row.name })}
                            aria-haspopup="dialog"
                            onClick={() => onWarning(row, warning)}
                        >
                            !
                        </Button>
                    )}
                </div>
            </th>
            {competitions.map((c) => {
                const picked = isPicked(row, c.id, changes);
                const application = row.applications[c.id];
                const fixed = application !== undefined && isFixed(application.status);
                const { text, sub } = cellText(t, row, c, picked);
                const stateClass = fixed
                    ? "table-secondary"
                    : picked
                      ? c.sent
                          ? "table-success fw-semibold"
                          : "table-success"
                      : c.sent
                        ? "bg-success-subtle"
                        : application
                          ? "table-primary"
                          : "";
                return (
                    <td key={c.id} className={`p-0 ${stateClass}`}>
                        <CellButton
                            label={`${row.name}, ${c.categories.join(", ") || c.event_name}`}
                            text={text}
                            sub={sub}
                            picked={picked}
                            fixed={fixed}
                            sent={c.sent !== null}
                            ringed={picked && application !== undefined}
                            onClick={(shift) => onToggle(row, c, shift)}
                        />
                    </td>
                );
            })}
            <td className="text-nowrap">
                <Button variant="link" size="sm" className="p-1" onClick={onHide} title={t("grid.hideRow")}>
                    <i className="bi bi-eye-slash" aria-hidden="true" />
                    <span className="visually-hidden">{t("grid.hideRowNamed", { name: row.name })}</span>
                </Button>
                <Button
                    variant="link"
                    size="sm"
                    className="p-1 text-danger"
                    onClick={onRemove}
                    title={t("grid.removeRow")}
                >
                    <i className="bi bi-x-lg" aria-hidden="true" />
                    <span className="visually-hidden">{t("grid.removeRowNamed", { name: row.name })}</span>
                </Button>
            </td>
        </tr>
    );
}

function CellButton({
    label,
    text,
    sub,
    picked,
    fixed,
    sent,
    ringed,
    onClick,
}: {
    label: string;
    text: string;
    sub?: string;
    picked: boolean;
    fixed: boolean;
    sent: boolean;
    ringed: boolean;
    onClick: (shift: boolean) => void;
}): ReactNode {
    return (
        <button
            type="button"
            role="checkbox"
            aria-checked={picked}
            aria-label={`${label}: ${[text, sub].filter(Boolean).join(", ") || "-"}`}
            aria-describedby={sent ? "assignment-sent-hint" : undefined}
            aria-disabled={fixed || undefined}
            className="btn btn-link text-reset text-decoration-none w-100 h-100 rounded-0 py-2"
            style={{ minHeight: "3.25rem", boxShadow: ringed ? "inset 0 0 0 2px var(--bs-primary)" : undefined }}
            onClick={(event) => !fixed && onClick(event.shiftKey)}
        >
            {picked && <i className="bi bi-check-lg me-1" aria-hidden="true" />}
            {text}
            {sub && <div className="small fw-normal text-body-secondary">{sub}</div>}
        </button>
    );
}

export default AssignmentTable;
