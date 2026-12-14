import { useState } from "react";
import { Alert, Button, Form } from "react-bootstrap";
import { useTranslation } from "react-i18next";
import { Link, useNavigate } from "react-router-dom";
import { toast } from "react-toastify";
import { useQueryClient } from "@tanstack/react-query";
import RefereePicker from "../../../components/RefereePicker";
import SubmitButton from "../../../components/SubmitButton";
import { useConfirm } from "../../../hooks/useConfirm";
import { useUnsavedChangesGuard } from "../../../hooks/useUnsavedChangesGuard";
import { errorMessages } from "../../../lib/errors";
import { RefereeOptionType } from "../../../lib/types";
import { useSaveAssignmentMutation } from "../hooks/useAssignmentQueries";
import {
    AssignmentData,
    AssignmentGroup,
    AssignmentRow,
    cellKey,
    Changes,
    fill,
    isPicked,
    payload,
    pickCounts,
    RowWarning,
    toggled,
} from "../utils/Assignment";
import AssignmentTable from "./AssignmentTable";
import WarningDialog from "./WarningDialog";

type Props = {
    data: AssignmentData;
    /** The referees that can be added to the grid. */
    referees: RefereeOptionType[];
    groups: AssignmentGroup[];
    /** The ids of the added referees and groups, to load their rows. */
    added: number[];
    addedGroups: number[];
    onAddReferee: (referee: number) => void;
    onAddGroup: (group: number) => void;
    onRemoveAdded: (referee: number) => void;
    /** The query key of the grid, to show the saved picks in it. */
    gridKey: readonly unknown[];
};

/** The grid of referees and competitions with the controls around it. */
function AssignmentGrid({
    data,
    referees,
    groups,
    added,
    addedGroups,
    onAddReferee,
    onAddGroup,
    onRemoveAdded,
    gridKey,
}: Props) {
    const { t } = useTranslation(["assignment", "common"]);
    const queryClient = useQueryClient();
    const navigate = useNavigate();
    const [changes, setChanges] = useState<Changes>(new Map());
    const [hiddenRows, setHiddenRows] = useState<ReadonlySet<number>>(new Set());
    const [hiddenColumns, setHiddenColumns] = useState<ReadonlySet<number>>(new Set());
    const [removed, setRemoved] = useState<ReadonlySet<number>>(new Set());
    const [onlyWarnings, setOnlyWarnings] = useState(false);
    const [warning, setWarning] = useState<{ row: AssignmentRow; warning: RowWarning } | null>(null);
    const [hint, setHint] = useState(false);
    const [errors, setErrors] = useState<string[]>([]);
    const [saved, setSaved] = useState(false);
    const [group, setGroup] = useState("");
    const { confirm, dialog } = useConfirm();
    const mutation = useSaveAssignmentMutation();

    const dirty = changes.size > 0;
    const { allowLeaving } = useUnsavedChangesGuard(dirty, confirm);
    const rows = data.referees.filter((r) => !removed.has(r.referee));
    const competitions = data.competitions;
    const visibleCompetitions = competitions.filter((c) => !hiddenColumns.has(c.id));
    const counts = pickCounts(rows, competitions, changes);
    const hasWarning = (r: AssignmentRow) => {
        const picked = competitions.filter((c) => isPicked(r, c.id, changes)).length;
        return picked + r.outside_appointments.length > 1 && picked > 0;
    };
    const shownRows = rows
        .filter((r) => !hiddenRows.has(r.referee))
        .filter((r) => !onlyWarnings || competitions.length === 0 || hasWarning(r));
    const hiddenRowList = rows.filter((r) => hiddenRows.has(r.referee));
    const hiddenWarnings = hiddenRowList.filter(
        (r) => competitions.filter((c) => isPicked(r, c.id, changes)).length > 1,
    ).length;
    const complete = competitions.filter(
        (c) => !hiddenColumns.has(c.id) && ["full", "over"].includes(fill(c, counts.get(c.id) ?? 0)),
    );
    const events = new Set(competitions.map((c) => c.event));

    function toggle(row: AssignmentRow, competition: (typeof competitions)[number], shift: boolean) {
        if (competition.sent && !shift) {
            setHint(true);
            return;
        }
        setHint(false);
        setSaved(false);
        setChanges((current) => toggled(row, competition.id, current));
    }

    function remove(row: AssignmentRow) {
        // Taking a referee out of the overview also takes back their picks.
        setChanges((current) => {
            const next = new Map(current);
            competitions.forEach((c) => {
                if (row.picked.includes(c.id)) next.set(cellKey(row.referee, c.id), false);
                else next.delete(cellKey(row.referee, c.id));
            });
            return next;
        });
        setRemoved((current) => new Set(current).add(row.referee));
        onRemoveAdded(row.referee);
    }

    function save() {
        setErrors([]);
        mutation.mutate(payload(rows, competitions, changes), {
            onSuccess: (result) => {
                queryClient.setQueryData(gridKey, result);
                setChanges(new Map());
                setSaved(true);
                toast.success(t("saved"));
            },
            onError: (error) => setErrors(errorMessages(error, t("saveFailed"))),
        });
    }

    function addGroup() {
        const id = Number(group);
        if (id) onAddGroup(id);
        setGroup("");
    }

    const listed = new Set(rows.map((r) => r.referee));
    const options = referees.filter((r) => !listed.has(r.id));
    const hidden = hiddenRows.size > 0 || hiddenColumns.size > 0;

    return (
        <>
            <div className="d-flex flex-wrap align-items-center gap-2 mb-2">
                <Form.Check
                    type="switch"
                    id="assignment-only-warnings"
                    label={t("onlyWarnings")}
                    checked={onlyWarnings}
                    onChange={(e) => setOnlyWarnings(e.target.checked)}
                />
                <Button
                    variant="outline-secondary"
                    size="sm"
                    disabled={complete.length === 0}
                    onClick={() => setHiddenColumns(new Set([...hiddenColumns, ...complete.map((c) => c.id)]))}
                >
                    <i className="bi bi-eye-slash" aria-hidden="true" /> {t("hideComplete")}
                </Button>
            </div>
            {hidden && (
                <div className="d-flex flex-wrap gap-2 mb-2" role="status">
                    {hiddenColumns.size > 0 && (
                        <HiddenChip
                            text={t("hiddenCompetitions", {
                                count: hiddenColumns.size,
                                names: competitions
                                    .filter((c) => hiddenColumns.has(c.id))
                                    .map(
                                        (c) =>
                                            `${c.categories.join(", ") || c.event_name} (${t("picked", { count: counts.get(c.id) ?? 0 })})`,
                                    )
                                    .join(", "),
                            })}
                            action={t("show")}
                            onAction={() => setHiddenColumns(new Set())}
                        />
                    )}
                    {hiddenRows.size > 0 && (
                        <HiddenChip
                            text={
                                t("hiddenReferees", { count: hiddenRowList.length }) +
                                (hiddenWarnings ? ` ${t("hiddenWarnings", { count: hiddenWarnings })}` : "")
                            }
                            action={t("show")}
                            onAction={() => setHiddenRows(new Set())}
                        />
                    )}
                    <HiddenChip
                        text=""
                        action={t("showAll")}
                        onAction={() => {
                            setHiddenColumns(new Set());
                            setHiddenRows(new Set());
                        }}
                    />
                </div>
            )}
            {visibleCompetitions.length === 0 ? (
                <Alert variant="info">{t("allHidden")}</Alert>
            ) : shownRows.length === 0 ? (
                <Alert variant="info">{t("noRows")}</Alert>
            ) : (
                <AssignmentTable
                    rows={shownRows}
                    allRows={rows}
                    competitions={visibleCompetitions}
                    changes={changes}
                    showEvents={events.size > 1}
                    onToggle={toggle}
                    onHideRow={(referee) => setHiddenRows((current) => new Set(current).add(referee))}
                    onHideCompetition={(id) => setHiddenColumns((current) => new Set(current).add(id))}
                    onRemoveRow={remove}
                    onWarning={(row, w) => setWarning({ row, warning: w })}
                />
            )}
            <div aria-live="polite" className="mt-2">
                {hint && (
                    <Alert variant="info" className="py-2">
                        {t("sentHint")}
                    </Alert>
                )}
            </div>
            {errors.length > 0 && (
                <Alert variant="danger" role="alert">
                    {errors.map((e) => (
                        <div key={e}>{e}</div>
                    ))}
                </Alert>
            )}
            {saved && (
                <Alert variant="success">
                    <p className="mb-2">{t("savedNext")}</p>
                    <ul className="mb-0">
                        {competitions.map((c) => (
                            <li key={c.id}>
                                <Link to={`/competitions/${c.id}/invitation`}>
                                    {c.event_name}, {c.categories.join(", ")} {c.location}
                                </Link>
                            </li>
                        ))}
                    </ul>
                </Alert>
            )}
            <div className="d-flex flex-wrap justify-content-between align-items-center gap-2 my-3">
                <span className="text-body-secondary" aria-live="polite">
                    {dirty ? t("unsaved", { count: changes.size }) : t("noChanges")}
                </span>
                <div className="d-flex gap-2">
                    <Button
                        variant="outline-secondary"
                        onClick={() => {
                            allowLeaving();
                            navigate("/assignment");
                        }}
                        disabled={mutation.isPending}
                    >
                        {t("back")}
                    </Button>
                    <SubmitButton
                        type="button"
                        busy={mutation.isPending}
                        busyLabel={t("saving")}
                        disabled={!dirty}
                        onClick={save}
                    >
                        {t("save")}
                    </SubmitButton>
                </div>
            </div>

            <section className="mt-4" aria-labelledby="assignment-add">
                <h2 id="assignment-add" className="h5">
                    {t("add.title")}
                </h2>
                <div className="row g-3">
                    <RefereePicker
                        id="assignment-add-referee"
                        className="col-md-6"
                        label={t("add.referee")}
                        options={options}
                        placeholder={t("add.placeholder")}
                        addLabel={t("add.button")}
                        onAdd={(referee) => onAddReferee(referee.id)}
                    />
                    <Form.Group className="col-md-6">
                        <Form.Label htmlFor="assignment-add-group">{t("add.group")}</Form.Label>
                        <div className="d-flex gap-2">
                            <Form.Select
                                id="assignment-add-group"
                                value={group}
                                onChange={(e) => setGroup(e.target.value)}
                            >
                                <option value="">{t("add.groupPlaceholder")}</option>
                                {groups
                                    .filter((g) => !addedGroups.includes(g.id))
                                    .map((g) => (
                                        <option key={g.id} value={g.id}>
                                            {g.name} ({g.count})
                                        </option>
                                    ))}
                            </Form.Select>
                            <Button
                                variant="outline-primary"
                                className="text-nowrap"
                                disabled={!group}
                                onClick={addGroup}
                            >
                                {t("add.groupButton")}
                            </Button>
                        </div>
                    </Form.Group>
                </div>
                {added.length > 0 && <p className="small text-body-secondary mt-2">{t("add.note")}</p>}
            </section>

            <section className="mt-4" aria-labelledby="assignment-help-title">
                <h2 id="assignment-help-title" className="h5">
                    {t("help.title")}
                </h2>
                <div id="assignment-help">
                    <ul className="list-unstyled d-flex flex-wrap gap-3 small">
                        <Legend className="table-primary">{t("help.applied")}</Legend>
                        <Legend className="table-success">{t("help.picked")}</Legend>
                        <Legend className="bg-success-subtle">{t("help.sent")}</Legend>
                        <Legend className="table-warning">{t("help.warning")}</Legend>
                    </ul>
                    <p className="mb-1">{t("help.click")}</p>
                    <p className="mb-1" id="assignment-sent-hint">
                        {t("help.shift")}
                    </p>
                    <p className="mb-1">{t("help.hide")}</p>
                    <p className="mb-0">{t("help.save")}</p>
                </div>
            </section>

            {warning && (
                <WarningDialog name={warning.row.name} warning={warning.warning} onClose={() => setWarning(null)} />
            )}
            {dialog}
        </>
    );
}

function Legend({ className, children }: { className: string; children: string }) {
    return (
        <li>
            <span
                className={`d-inline-block border me-1 align-middle ${className}`}
                style={{ width: "1.2rem", height: "0.9rem" }}
                aria-hidden="true"
            />
            {children}
        </li>
    );
}

function HiddenChip({ text, action, onAction }: { text: string; action: string; onAction: () => void }) {
    return (
        <span className="border rounded-pill px-3 py-1 small bg-body">
            {text && <span className="me-2">{text}</span>}
            <Button variant="link" size="sm" className="p-0 align-baseline" onClick={onAction}>
                {action}
            </Button>
        </span>
    );
}

export default AssignmentGrid;
