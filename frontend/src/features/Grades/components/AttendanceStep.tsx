import { FormEvent, useEffect, useState } from "react";
import { Alert, Badge, Button, Form, Table } from "react-bootstrap";
import { useNavigate } from "react-router-dom";
import { useTranslation } from "react-i18next";
import { toast } from "react-toastify";
import RefereePicker from "../../../components/RefereePicker";
import SubmitButton from "../../../components/SubmitButton";
import { useDirtyState } from "../../../hooks/useDirtyState";
import { useConfirm } from "../../../hooks/useConfirm";
import { useRefereesQuery } from "../../../hooks/useQueries";
import { RefereeOptionType } from "../../../lib/types";
import { useUnsavedChangesGuard } from "../../../hooks/useUnsavedChangesGuard";
import { useSaveAttendanceMutation } from "../hooks/useGradeQueries";
import {
    ATTENDANCE_OPTIONS,
    attendanceErrors,
    AttendanceForm,
    attendanceForm,
    attendancePayload,
    gradesToRemove,
    markAllAttended,
    stepPath,
} from "../utils/Attendance";
import { Attendance, AttendanceOverviewType } from "../utils/Grades";
import { errorMessages } from "../../../lib/errors";
import AttendancePage from "./AttendancePage";

function AddReferee({
    listed,
    onAdd,
    disabled,
}: {
    listed: Set<number>;
    onAdd: (r: RefereeOptionType) => void;
    disabled: boolean;
}) {
    const { t } = useTranslation(["grades", "common"]);
    const query = useRefereesQuery();
    const options = (query.data ?? []).filter((r) => !listed.has(r.id));
    return (
        <RefereePicker
            id="attendance-add"
            className="mb-3 form-narrow"
            label={t("attendanceStep.add")}
            placeholder={query.isError ? t("attendanceStep.refereesFailed") : t("common:select.choose")}
            addLabel={t("attendanceStep.addAsAttended")}
            help={t("attendanceStep.addHelp")}
            options={options}
            disabled={disabled || query.isLoading}
            onAdd={onAdd}
        />
    );
}

function AttendanceContent({ data }: { data: AttendanceOverviewType }) {
    const { t } = useTranslation(["grades", "common"]);
    const navigate = useNavigate();
    const competition = data.competition;
    const [form, setForm] = useState<AttendanceForm>(() => attendanceForm(data));
    const [errors, setErrors] = useState<string[]>([]);
    const [next, setNext] = useState(false);
    // Marks the referees without a choice once saving was tried.
    const [showMissing, setShowMissing] = useState(false);
    const { confirm, choose, dialog } = useConfirm();
    const { dirty, markSaved } = useDirtyState(attendancePayload(data, form));
    const mutation = useSaveAttendanceMutation(competition.id, competition.event);
    useUnsavedChangesGuard(dirty, confirm, {
        choose,
        label: (pathname) =>
            pathname === stepPath(competition.id, "grades")
                ? t("attendanceStep.saveAndOpen")
                : t("common:unsaved.saveAndLeave"),
        save: persist,
    });
    const listed = new Set([...data.referees.map((r) => r.referee), ...form.added.map((a) => a.referee)]);

    // Continue once the saved form no longer counts as changed.
    useEffect(() => {
        if (next && !dirty) navigate(stepPath(competition.id, "grades"));
    }, [next, dirty, navigate, competition.id]);

    function setChoice(application: number, value: Attendance) {
        setForm((current) => ({ ...current, choices: { ...current.choices, [application]: value } }));
    }

    async function save(e: FormEvent) {
        e.preventDefault();
        if ((await persist()) && data.can_enter_grades) setNext(true);
    }

    /** Save the attendance; tells whether it was saved. */
    async function persist(): Promise<boolean> {
        const problems = attendanceErrors(data, form);
        if (problems.length) {
            setErrors(problems);
            setShowMissing(true);
            return false;
        }
        const removed = gradesToRemove(data, form);
        if (removed.length) {
            const confirmed = await confirm({
                title: t("attendanceStep.removeTitle"),
                body: t("attendanceStep.removeBody", { names: removed.join(", ") }),
                confirmLabel: t("attendanceStep.removeConfirm"),
            });
            if (!confirmed) return false;
        }
        try {
            const result = await mutation.mutateAsync(attendancePayload(data, form));
            setErrors([]);
            const fresh = attendanceForm(result);
            setForm(fresh);
            markSaved(attendancePayload(result, fresh));
            toast.success(t("attendanceStep.saved"));
            if (result.removed_grades?.length) {
                toast.info(t("attendanceStep.removed", { names: result.removed_grades.join(", ") }));
            }
            return true;
        } catch (error) {
            setErrors(errorMessages(error, t("attendanceStep.saveFailed")));
            return false;
        }
    }

    const busy = mutation.isPending;
    return (
        <Form onSubmit={save} noValidate>
            {dialog}
            <p className="text-body-secondary">{t("attendanceStep.intro")}</p>
            <div className="d-flex flex-wrap gap-2 mb-2">
                <Button
                    variant="outline-primary"
                    onClick={() => setForm(markAllAttended(data, form))}
                    disabled={busy || data.referees.length === 0}
                >
                    <i className="bi bi-check2-all" aria-hidden="true" /> {t("attendanceStep.markAll")}
                </Button>
            </div>
            {data.referees.length === 0 && form.added.length === 0 ? (
                <p className="text-body-secondary">{t("attendanceStep.none")}</p>
            ) : (
                <Table size="sm" hover responsive className="align-middle mb-3 table-cards">
                    <thead>
                        <tr>
                            <th>{t("attendanceStep.referee")}</th>
                            <th>{t("attendanceStep.role")}</th>
                            <th>{t("common:titles.attendance")}</th>
                        </tr>
                    </thead>
                    <tbody>
                        {data.referees.map((row) => (
                            <tr key={row.application}>
                                <td className="text-break" data-label={t("attendanceStep.referee")}>
                                    {row.name}
                                    {!row.invited && (
                                        <Badge bg="body-tertiary" className="border text-body fw-normal ms-2">
                                            {t("attendanceStep.notInvited")}
                                        </Badge>
                                    )}
                                </td>
                                <td data-label={t("attendanceStep.role")}>{row.role_display}</td>
                                <td data-label={t("common:titles.attendance")}>
                                    <Form.Select
                                        size="sm"
                                        className="table-select-wide"
                                        aria-label={t("attendanceStep.attendanceOf", { name: row.name })}
                                        value={form.choices[row.application] ?? ""}
                                        isInvalid={showMissing && !form.choices[row.application]}
                                        disabled={busy}
                                        onChange={(e) => setChoice(row.application, e.target.value as Attendance)}
                                    >
                                        {!form.choices[row.application] && (
                                            <option value="" disabled>
                                                {t("common:select.choose")}
                                            </option>
                                        )}
                                        {ATTENDANCE_OPTIONS.map((o) => (
                                            <option key={o.value} value={o.value}>
                                                {o.label}
                                            </option>
                                        ))}
                                    </Form.Select>
                                </td>
                            </tr>
                        ))}
                        {form.added.map((added) => (
                            <tr key={`added-${added.referee}`}>
                                <td className="text-break">
                                    {added.name}
                                    <Badge bg="info" text="dark" className="fw-normal ms-2">
                                        {t("attendanceStep.added")}
                                    </Badge>
                                </td>
                                <td>{t("attendanceStep.refereeRole")}</td>
                                <td>
                                    {t("attendance.attended")}
                                    <Button
                                        variant="link"
                                        size="sm"
                                        className="px-2 py-1 ms-1 lh-1 text-body-secondary"
                                        aria-label={t("attendanceStep.remove", { name: added.name })}
                                        disabled={busy}
                                        onClick={() =>
                                            setForm((current) => ({
                                                ...current,
                                                added: current.added.filter((a) => a.referee !== added.referee),
                                            }))
                                        }
                                    >
                                        <i className="bi bi-x-lg" aria-hidden="true" />
                                    </Button>
                                </td>
                            </tr>
                        ))}
                    </tbody>
                </Table>
            )}
            <AddReferee
                listed={listed}
                disabled={busy}
                onAdd={(r) =>
                    setForm((current) => ({ ...current, added: [...current.added, { referee: r.id, name: r.name }] }))
                }
            />
            {errors.length > 0 && (
                <Alert variant="danger" role="alert">
                    {errors.length === 1 ? (
                        errors[0]
                    ) : (
                        <ul className="mb-0">
                            {errors.map((message) => (
                                <li key={message}>{message}</li>
                            ))}
                        </ul>
                    )}
                </Alert>
            )}
            <SubmitButton busy={busy} busyLabel={t("common:saving")}>
                {data.can_enter_grades ? t("attendanceStep.submit") : t("common:actions.save")}
            </SubmitButton>
        </Form>
    );
}

/** Step 1: who of the invited referees attended, and who else came. */
function AttendanceStep({ pk }: { pk: number }) {
    return (
        <AttendancePage pk={pk} step="attendance">
            {(data) => <AttendanceContent key={data.competition.id} data={data} />}
        </AttendancePage>
    );
}

export default AttendanceStep;
