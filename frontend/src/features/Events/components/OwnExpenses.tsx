import { useState } from "react";
import { Alert, Badge, Card, Form, Table } from "react-bootstrap";
import { useTranslation } from "react-i18next";
import { useQueryClient } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { toast } from "react-toastify";
import LoadError from "../../../components/LoadError";
import LoadingIndicator from "../../../components/LoadingIndicator";
import SubmitButton from "../../../components/SubmitButton";
import { errorMessages, httpStatus } from "../../../lib/errors";
import { formatDate } from "../../../lib/helper";
import { queryKeys } from "../../../lib/queryKeys";
import { useOwnExpensesQuery } from "../hooks/useEventsQueries";
import { localDay } from "../utils/Accommodation";
import {
    confirmOwnExpenses,
    COST_FIELDS,
    dayField,
    isAmount,
    OwnExpenseType,
    rowDraft,
    RowDraft,
    saveOwnExpenses,
    toAmount,
} from "../utils/Expenses";

/**
 * The expenses a head referee entered for the referee, to check and confirm.
 * The referee changes the amounts that are not locked and enters their IBAN
 * if asked for. A change needs the head referee's confirmation as well.
 */
function OwnExpenses({ event }: { event: number }) {
    const { t } = useTranslation(["events", "common"]);
    const queryClient = useQueryClient();
    const query = useOwnExpensesQuery(event);
    const row = query.data;
    const [edited, setDraft] = useState<RowDraft | null>(null);
    const [iban, setIban] = useState("");
    const [busy, setBusy] = useState<"save" | "confirm" | null>(null);
    const [errors, setErrors] = useState<string[]>([]);
    const draft = edited ?? (row ? rowDraft(row) : null);

    function update(next: OwnExpenseType) {
        queryClient.setQueryData(queryKeys.ownExpenses(event), next);
        queryClient.invalidateQueries({ queryKey: queryKeys.dashboard() });
        // The sheet of the head referees and its history show the change too.
        queryClient.invalidateQueries({
            queryKey: queryKeys.eventExpenses(event),
            predicate: (query) => query.queryKey[3] !== "mine",
        });
        setDraft(null);
        setIban("");
        setErrors([]);
    }

    if (query.isLoading) return <LoadingIndicator />;
    if (query.isError && httpStatus(query.error) === 403) {
        return <Alert variant="info">{t("expenses.own.none")}</Alert>;
    }
    if (query.isError || !row || !draft) {
        return <LoadError message={t("expenses.own.loadFailed")} onRetry={() => query.refetch()} />;
    }

    const locked = new Set(row.locked_fields);
    const closed = row.status === "confirmed";
    const saved = rowDraft(row);
    const dirty =
        COST_FIELDS.some((f) => toAmount(saved[f]) !== toAmount(draft[f])) ||
        Object.keys(saved.days).some((id) => toAmount(saved.days[id]) !== toAmount(draft.days[id])) ||
        iban.trim() !== "";
    const invalid = [draft.travel, draft.meals, draft.accommodation, ...Object.values(draft.days)].some(
        (v) => !isAmount(v),
    );
    const needsIban = row.iban_requested && row.iban_missing;

    const all = [
        ...COST_FIELDS.map((f) => ({ key: f, label: t(`expenses.sheet.${f}`), value: draft[f], saved: row[f] })),
        ...row.competitions
            .filter((c) => row.present_days.includes(c.id))
            .map((c) => ({
                key: dayField(c.id),
                label: formatDate(localDay(c.start)),
                value: draft.days[String(c.id)] ?? "",
                saved: row.days[String(c.id)] ?? null,
            })),
    ];
    // A locked field without an amount (empty or zero) has nothing to confirm or change.
    const fields = all.filter((f) => !(locked.has(f.key) && (f.saved === null || Number(f.saved) === 0)));

    function change(key: string, value: string) {
        if (!draft) return;
        setDraft(
            key.startsWith("day:")
                ? { ...draft, days: { ...draft.days, [key.slice(4)]: value } }
                : { ...draft, [key]: value },
        );
    }

    async function save() {
        if (!row || !draft) return;
        setBusy("save");
        try {
            update(await saveOwnExpenses(event, row, draft, iban.trim() === "" ? undefined : iban.trim()));
            toast.success(t("expenses.own.saved"));
        } catch (error) {
            setErrors(errorMessages(error, t("expenses.own.saveFailed")));
        } finally {
            setBusy(null);
        }
    }

    // With unsaved changes, confirming saves them: the head referee then confirms the change.
    async function confirm() {
        setBusy("confirm");
        try {
            if (dirty && row && draft) {
                update(await saveOwnExpenses(event, row, draft, iban.trim() === "" ? undefined : iban.trim()));
                toast.success(t("expenses.own.sent"));
            } else {
                update(await confirmOwnExpenses(event));
                toast.success(t("expenses.own.confirmed"));
            }
        } catch (error) {
            setErrors(errorMessages(error, t("expenses.own.confirmFailed")));
        } finally {
            setBusy(null);
        }
    }

    return (
        <Card as="section" aria-labelledby="own-expenses-title">
            <Card.Body>
                <Card.Title as="h1" className="h4" id="own-expenses-title">
                    {t("expenses.own.title")}{" "}
                    {row.status && (
                        <Badge bg={closed ? "success" : "secondary"} className="fs-6 align-middle">
                            {t(`expenses.sheet.statuses.${row.status}`)}
                        </Badge>
                    )}
                </Card.Title>
                <p className="text-body-secondary">
                    {row.status === "referee_changed"
                        ? t("expenses.own.waiting")
                        : closed
                          ? t("expenses.own.done")
                          : t("expenses.own.intro")}
                </p>
                <Table responsive size="sm" className="align-middle w-auto">
                    <tbody>
                        {fields.map((f) => (
                            <tr key={f.key}>
                                <th scope="row" className="fw-normal pe-4">
                                    {f.label}
                                    {locked.has(f.key) && (
                                        <i
                                            className="bi bi-lock-fill ms-2 text-body-secondary"
                                            title={t("expenses.own.locked")}
                                            aria-label={t("expenses.own.locked")}
                                        />
                                    )}
                                </th>
                                <td>
                                    <Form.Control
                                        size="sm"
                                        inputMode="decimal"
                                        className="text-end"
                                        aria-label={f.label}
                                        value={f.value}
                                        disabled={closed || locked.has(f.key)}
                                        isInvalid={!isAmount(f.value)}
                                        onChange={(e) => change(f.key, e.target.value)}
                                    />
                                </td>
                            </tr>
                        ))}
                        <tr>
                            <th scope="row" className="pe-4">
                                {t("expenses.sheet.total")}
                            </th>
                            <td className="text-end">{row.total ?? ""}</td>
                        </tr>
                    </tbody>
                </Table>
                {needsIban && (
                    <Form.Group className="mb-3" controlId="own-expenses-iban">
                        <Form.Label>{t("expenses.own.iban")}</Form.Label>
                        <Form.Control
                            value={iban}
                            disabled={closed}
                            autoComplete="off"
                            onChange={(e) => setIban(e.target.value)}
                        />
                        <Form.Text>{t("expenses.own.ibanHelp")}</Form.Text>
                    </Form.Group>
                )}
                {errors.length > 0 && (
                    <Alert variant="danger">
                        {errors.map((text) => (
                            <div key={text}>{text}</div>
                        ))}
                    </Alert>
                )}
                {!closed && (
                    <div className="d-flex flex-wrap gap-2">
                        <SubmitButton
                            type="button"
                            variant="outline-primary"
                            busy={busy === "save"}
                            busyLabel={t("expenses.sheet.saving")}
                            disabled={!dirty || invalid}
                            onClick={save}
                        >
                            {t("expenses.own.save")}
                        </SubmitButton>
                        <SubmitButton
                            type="button"
                            busy={busy === "confirm"}
                            busyLabel={t("expenses.own.confirming")}
                            disabled={
                                invalid ||
                                (!dirty && row.status === "referee_changed") ||
                                (needsIban && iban.trim() === "")
                            }
                            onClick={confirm}
                        >
                            <i className="bi bi-check-lg" aria-hidden="true" /> {t("expenses.own.confirm")}
                        </SubmitButton>
                        <Link to={`/events/${event}`} className="btn btn-link">
                            {t("expenses.own.toEvent")}
                        </Link>
                    </div>
                )}
            </Card.Body>
        </Card>
    );
}

export default OwnExpenses;
