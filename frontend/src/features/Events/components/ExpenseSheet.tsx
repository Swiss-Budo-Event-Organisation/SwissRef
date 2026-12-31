import ModalHeader from "../../../components/ModalHeader";
import { useId, useState } from "react";
import { Alert, Badge, Button, Form, Modal, Table } from "react-bootstrap";
import { useTranslation } from "react-i18next";
import { useQueryClient } from "@tanstack/react-query";
import { toast } from "react-toastify";
import CollapsibleCard from "../../../components/CollapsibleCard";
import LoadError from "../../../components/LoadError";
import LoadingIndicator from "../../../components/LoadingIndicator";
import SubmitButton from "../../../components/SubmitButton";
import { errorMessages, httpStatus } from "../../../lib/errors";
import { formatDate, formatDateTime } from "../../../lib/helper";
import { queryKeys } from "../../../lib/queryKeys";
import { useExpenseLogQuery, useExpenseSheetQuery } from "../hooks/useEventsQueries";
import {
    COST_FIELDS,
    dayField,
    expenseRowStep,
    ExpenseRowType,
    ExpenseSheetType,
    isAmount,
    isChanged,
    requestConfirmation,
    RowDraft,
    saveExpenseSheet,
    setColumn,
    SheetDraft,
    sheetDraft,
} from "../utils/Expenses";
import { localDay } from "../utils/Accommodation";

type Column = { key: string; label: string };

const STATUS_VARIANTS = { draft: "secondary", requested: "warning", referee_changed: "info", confirmed: "success" };

/** The text of an amount cell; days only exist for the days a referee is present. */
function valueOf(row: RowDraft | undefined, key: string): string {
    if (!row) return "";
    return key.startsWith("day:") ? (row.days[key.slice(4)] ?? "") : row[key as (typeof COST_FIELDS)[number]];
}

/** Asks the referees to confirm: which fields stay locked for them and whether to ask for missing IBANs. */
function RequestModal({
    event,
    sheet,
    draft,
    locked,
    columns,
    onHide,
    onDone,
}: {
    event: number;
    sheet: ExpenseSheetType;
    /** The unsaved changes, which are saved first; null if there are none. */
    draft: SheetDraft | null;
    locked: Set<string>;
    columns: Column[];
    onHide: () => void;
    onDone: (sheet: ExpenseSheetType) => void;
}) {
    const { t } = useTranslation(["events", "common"]);
    const titleId = useId();
    const askId = useId();
    // Unsaved rows exist once the sheet is saved, so then everybody is asked.
    const rows = draft ? sheet.rows : sheet.rows.filter((r) => r.status !== null);
    const missing = rows.filter((r) => r.iban_missing).length;
    const [askIban, setAskIban] = useState(missing > 0);
    // Switched off by default only when nobody lacks an IBAN; the server asks only those who do.
    const [busy, setBusy] = useState(false);
    const [errors, setErrors] = useState<string[]>([]);
    const lockedLabels = columns.filter((c) => locked.has(c.key)).map((c) => c.label);

    async function submit() {
        setBusy(true);
        try {
            if (draft) await saveExpenseSheet(event, sheet, draft);
            const result = await requestConfirmation(event, {
                all: draft !== null,
                ...(draft ? {} : { referees: rows.map((r) => r.referee) }),
                locked_fields: [...locked],
                ask_iban: askIban,
            });
            toast.success(t("expenses.sheet.requested", { count: rows.length }));
            onDone(result);
        } catch (error) {
            setErrors(errorMessages(error, t("expenses.sheet.requestFailed")));
            setBusy(false);
        }
    }

    return (
        <Modal show onHide={busy ? undefined : onHide} aria-labelledby={titleId}>
            <ModalHeader closeButton={!busy}>
                <Modal.Title id={titleId}>{t("expenses.sheet.requestTitle")}</Modal.Title>
            </ModalHeader>
            <Modal.Body>
                {rows.length === 0 ? (
                    <p className="mb-0">{t("expenses.sheet.requestNone")}</p>
                ) : (
                    <>
                        <p>{t("expenses.sheet.requestIntro", { count: rows.length })}</p>
                        <p>
                            {lockedLabels.length > 0
                                ? t("expenses.sheet.requestLocked", { fields: lockedLabels.join(", ") })
                                : t("expenses.sheet.requestNoLocks")}
                        </p>
                        <Form.Check
                            id={askId}
                            type="checkbox"
                            label={t("expenses.sheet.askIban", { count: missing })}
                            checked={askIban}
                            disabled={busy}
                            onChange={(e) => setAskIban(e.target.checked)}
                        />
                    </>
                )}
                {errors.length > 0 && (
                    <Alert variant="danger" className="mt-3 mb-0">
                        {errors.map((text) => (
                            <div key={text}>{text}</div>
                        ))}
                    </Alert>
                )}
            </Modal.Body>
            <Modal.Footer>
                <Button variant="secondary" onClick={onHide} disabled={busy}>
                    {t("common:actions.cancel")}
                </Button>
                <SubmitButton
                    type="button"
                    busy={busy}
                    busyLabel={t("expenses.sheet.requesting")}
                    disabled={rows.length === 0}
                    onClick={submit}
                >
                    <i className="bi bi-send" aria-hidden="true" /> {t("expenses.sheet.request")}
                </SubmitButton>
            </Modal.Footer>
        </Modal>
    );
}

/** Who changed what in the expenses of the event, newest first. */
function ExpenseHistory({ event }: { event: number }) {
    const { t } = useTranslation("events");
    const [open, setOpen] = useState(false);
    const query = useExpenseLogQuery(event, open);
    return (
        <div className="mt-3">
            <CollapsibleCard title={t("expenses.sheet.history")} as="h3" open={open} onToggle={setOpen}>
                {query.isLoading ? (
                    <LoadingIndicator />
                ) : query.isError ? (
                    <LoadError message={t("expenses.sheet.historyFailed")} onRetry={() => query.refetch()} />
                ) : (query.data ?? []).length === 0 ? (
                    <p role="status" className="mb-0">
                        {t("expenses.sheet.historyNone")}
                    </p>
                ) : (
                    <ul className="list-unstyled small mb-0">
                        {(query.data ?? []).map((entry) => (
                            <li key={entry.id} className="mb-2">
                                <span className="text-body-secondary">{formatDateTime(entry.created)}</span>{" "}
                                <strong>{entry.actor?.repr ?? t("expenses.sheet.system")}</strong>:{" "}
                                {entry.action_display} {entry.target.repr}
                                {entry.changes.map((c) => (
                                    <div key={c.field} className="ms-3">
                                        {c.label ?? c.field}: {String(c.old ?? "–")} → {String(c.new ?? "–")}
                                    </div>
                                ))}
                            </li>
                        ))}
                    </ul>
                )}
            </CollapsibleCard>
        </div>
    );
}

/**
 * The expenses of all referees of an event, entered by its head referees,
 * invitors and admins: a row for each referee, a column for travel, meals,
 * accommodation and each competition day. A column can be filled for
 * everyone at once and locked, so that the referees cannot change it when
 * asked to confirm.
 */
function ExpenseSheet({ event, onHide }: { event: number; onHide: () => void }) {
    const { t } = useTranslation(["events", "common"]);
    const titleId = useId();
    const splitId = useId();
    const queryClient = useQueryClient();
    const query = useExpenseSheetQuery(event);
    const sheet = query.data;
    const [edited, setDraft] = useState<SheetDraft | null>(null);
    const [bulk, setBulk] = useState<Record<string, string>>({});
    const [locked, setLocked] = useState<Set<string>>(new Set());
    const [busy, setBusy] = useState(false);
    const [requesting, setRequesting] = useState(false);
    const [errors, setErrors] = useState<string[]>([]);
    const [outdated, setOutdated] = useState(false);
    const draft = edited ?? (sheet ? sheetDraft(sheet) : null);

    const columns: Column[] = sheet
        ? [
              { key: "travel", label: t("expenses.sheet.travel") },
              { key: "meals", label: t("expenses.sheet.meals") },
              { key: "accommodation", label: t("expenses.sheet.accommodation") },
              ...sheet.competitions.map((c) => ({ key: dayField(c.id), label: formatDate(localDay(c.start)) })),
          ]
        : [];

    function update(next: ExpenseSheetType) {
        queryClient.setQueryData(queryKeys.eventExpenses(event), next);
        queryClient.invalidateQueries({ queryKey: queryKeys.eventExpenseLog(event) });
        queryClient.invalidateQueries({ queryKey: queryKeys.dashboard() });
        setDraft(null);
        setErrors([]);
        setOutdated(false);
    }

    function edit(change: (current: SheetDraft) => SheetDraft) {
        if (draft) setDraft(change(draft));
    }

    function setCell(referee: number, key: string, value: string) {
        edit((current) => {
            const row = current.rows[referee];
            const next = key.startsWith("day:")
                ? { ...row, days: { ...row.days, [key.slice(4)]: value } }
                : { ...row, [key]: value };
            return { ...current, rows: { ...current.rows, [referee]: next } };
        });
    }

    const invalid =
        draft !== null &&
        (Object.values(draft.rows).some((row) =>
            [row.travel, row.meals, row.accommodation, ...Object.values(row.days)].some((v) => !isAmount(v)),
        ) ||
            !(draft.split.trim() === "" || /^([2-9]|[1-9]\d)$/.test(draft.split.trim())));
    const dirty = sheet !== undefined && draft !== null && isChanged(sheet, draft);

    async function save() {
        if (!sheet || !draft) return;
        setBusy(true);
        try {
            update(await saveExpenseSheet(event, sheet, draft));
            toast.success(t("expenses.sheet.saved"));
        } catch (error) {
            setErrors(errorMessages(error, t("expenses.sheet.saveFailed")));
        } finally {
            setBusy(false);
        }
    }

    async function step(row: ExpenseRowType, action: "confirm" | "reopen") {
        try {
            update(await expenseRowStep(event, row, action));
        } catch (error) {
            if (httpStatus(error) !== 409) {
                setErrors(errorMessages(error, t("expenses.sheet.stepFailed")));
                return;
            }
            // Show the saved amounts instead, to be checked and confirmed again.
            await query.refetch();
            setDraft(null);
            setErrors([]);
            setOutdated(true);
        }
    }

    function toggleLock(key: string) {
        setLocked((current) => {
            const next = new Set(current);
            if (!next.delete(key)) next.add(key);
            return next;
        });
    }

    return (
        <Modal show size="xl" centered scrollable onHide={busy ? undefined : onHide} aria-labelledby={titleId}>
            <ModalHeader closeButton={!busy}>
                <Modal.Title id={titleId}>{t("expenses.sheet.title")}</Modal.Title>
            </ModalHeader>
            <Modal.Body>
                {query.isLoading || (sheet && !draft) ? (
                    <LoadingIndicator />
                ) : query.isError || !sheet || !draft ? (
                    <LoadError message={t("expenses.sheet.loadFailed")} onRetry={() => query.refetch()} />
                ) : sheet.rows.length === 0 ? (
                    <p role="status">{t("expenses.sheet.none")}</p>
                ) : (
                    <>
                        <p className="text-body-secondary">{t("expenses.sheet.intro")}</p>
                        <Table responsive size="sm" className="align-middle">
                            <thead>
                                <tr>
                                    <th scope="col">{t("expenses.sheet.referee")}</th>
                                    {columns.map((c) => (
                                        <th scope="col" key={c.key} className="text-center">
                                            {c.label}
                                        </th>
                                    ))}
                                    <th scope="col">{t("expenses.sheet.total")}</th>
                                    <th scope="col">{t("expenses.sheet.status")}</th>
                                </tr>
                                <tr>
                                    <td className="text-body-secondary small">{t("expenses.sheet.forEveryone")}</td>
                                    {columns.map((c) => (
                                        <td key={c.key} style={{ minWidth: "9rem" }}>
                                            <div className="d-flex gap-1">
                                                <Form.Control
                                                    size="sm"
                                                    inputMode="decimal"
                                                    aria-label={t("expenses.sheet.setAll", { column: c.label })}
                                                    value={bulk[c.key] ?? ""}
                                                    isInvalid={!isAmount(bulk[c.key] ?? "")}
                                                    onChange={(e) => setBulk({ ...bulk, [c.key]: e.target.value })}
                                                />
                                                <Button
                                                    size="sm"
                                                    variant="outline-secondary"
                                                    disabled={!isAmount(bulk[c.key] ?? "")}
                                                    aria-label={t("expenses.sheet.applyAll", { column: c.label })}
                                                    onClick={() => edit((d) => setColumn(d, c.key, bulk[c.key] ?? ""))}
                                                >
                                                    <i className="bi bi-arrow-down" aria-hidden="true" />
                                                </Button>
                                                <Button
                                                    size="sm"
                                                    variant={locked.has(c.key) ? "secondary" : "outline-secondary"}
                                                    aria-pressed={locked.has(c.key)}
                                                    aria-label={t("expenses.sheet.lockColumn", { column: c.label })}
                                                    onClick={() => toggleLock(c.key)}
                                                >
                                                    <i
                                                        className={`bi ${locked.has(c.key) ? "bi-lock-fill" : "bi-unlock"}`}
                                                        aria-hidden="true"
                                                    />
                                                </Button>
                                            </div>
                                        </td>
                                    ))}
                                    <td />
                                    <td />
                                </tr>
                            </thead>
                            <tbody>
                                {sheet.rows.map((row) => {
                                    const present = new Set(row.present_days.map(dayField));
                                    const variant = row.status ? STATUS_VARIANTS[row.status] : "light";
                                    return (
                                        <tr key={row.referee}>
                                            <th scope="row" className="fw-normal">
                                                {row.name}
                                                {!row.on_form && (
                                                    <div className="small text-warning-emphasis">
                                                        {t("expenses.sheet.offForm")}
                                                    </div>
                                                )}
                                            </th>
                                            {columns.map((c) => {
                                                const absent = c.key.startsWith("day:") && !present.has(c.key);
                                                return (
                                                    <td key={c.key} className={absent ? "table-secondary" : undefined}>
                                                        <Form.Control
                                                            size="sm"
                                                            inputMode="decimal"
                                                            className="text-end"
                                                            aria-label={`${row.name}: ${c.label}`}
                                                            disabled={absent}
                                                            value={valueOf(draft.rows[row.referee], c.key)}
                                                            isInvalid={
                                                                !isAmount(valueOf(draft.rows[row.referee], c.key))
                                                            }
                                                            onChange={(e) =>
                                                                setCell(row.referee, c.key, e.target.value)
                                                            }
                                                        />
                                                    </td>
                                                );
                                            })}
                                            <td className="text-end">{row.total ?? ""}</td>
                                            <td>
                                                {row.status ? (
                                                    <Badge
                                                        bg={variant}
                                                        text={variant === "warning" ? "dark" : undefined}
                                                    >
                                                        {t(`expenses.sheet.statuses.${row.status}`)}
                                                    </Badge>
                                                ) : null}
                                                {row.status === "referee_changed" && (
                                                    <Button
                                                        size="sm"
                                                        variant="outline-success"
                                                        className="ms-2"
                                                        onClick={() => step(row, "confirm")}
                                                    >
                                                        {t("expenses.sheet.confirm")}
                                                    </Button>
                                                )}
                                                {row.status === "confirmed" && (
                                                    <Button
                                                        size="sm"
                                                        variant="outline-secondary"
                                                        className="ms-2"
                                                        onClick={() => step(row, "reopen")}
                                                    >
                                                        {t("expenses.sheet.reopen")}
                                                    </Button>
                                                )}
                                            </td>
                                        </tr>
                                    );
                                })}
                            </tbody>
                        </Table>
                        <div className="d-flex flex-wrap align-items-end gap-3">
                            <Form.Group controlId={splitId}>
                                <Form.Label>{t("expenses.sheet.split")}</Form.Label>
                                <Form.Control
                                    size="sm"
                                    inputMode="numeric"
                                    style={{ width: "6rem" }}
                                    value={draft.split}
                                    isInvalid={
                                        !(draft.split.trim() === "" || /^([2-9]|[1-9]\d)$/.test(draft.split.trim()))
                                    }
                                    onChange={(e) => edit((d) => ({ ...d, split: e.target.value }))}
                                />
                                <Form.Text>{t("expenses.sheet.splitHelp")}</Form.Text>
                            </Form.Group>
                            <p className="mb-2" aria-live="polite">
                                {t("expenses.sheet.sums", { total: sheet.total })}
                                {sheet.split ? ` · ${t("expenses.sheet.share", { share: sheet.share })}` : ""}
                            </p>
                        </div>
                        <ExpenseHistory event={event} />
                    </>
                )}
                {outdated && (
                    <Alert variant="warning" className="mt-3 mb-0">
                        {t("expenses.sheet.outdated")}
                    </Alert>
                )}
                {errors.length > 0 && (
                    <Alert variant="danger" className="mt-3 mb-0">
                        {errors.map((text) => (
                            <div key={text}>{text}</div>
                        ))}
                    </Alert>
                )}
            </Modal.Body>
            <Modal.Footer>
                <Button variant="secondary" onClick={onHide} disabled={busy}>
                    {t("common:actions.close")}
                </Button>
                <Button
                    variant="outline-primary"
                    disabled={!sheet || invalid || busy}
                    onClick={() => setRequesting(true)}
                >
                    <i className="bi bi-send" aria-hidden="true" /> {t("expenses.sheet.askConfirmation")}
                </Button>
                <SubmitButton
                    type="button"
                    busy={busy}
                    busyLabel={t("expenses.sheet.saving")}
                    disabled={!dirty || invalid}
                    onClick={save}
                >
                    <i className="bi bi-check-lg" aria-hidden="true" /> {t("common:actions.save")}
                </SubmitButton>
            </Modal.Footer>
            {requesting && sheet && (
                <RequestModal
                    event={event}
                    sheet={sheet}
                    draft={dirty ? draft : null}
                    locked={locked}
                    columns={columns}
                    onHide={() => setRequesting(false)}
                    onDone={(next) => {
                        update(next);
                        setRequesting(false);
                    }}
                />
            )}
        </Modal>
    );
}

export default ExpenseSheet;
