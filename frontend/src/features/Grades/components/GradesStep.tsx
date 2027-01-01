import FeedbackList from "../../Feedback/components/FeedbackList";
import { FormEvent, useState } from "react";
import { Alert, Button, Form, Table } from "react-bootstrap";
import { Link } from "react-router-dom";
import { useTranslation } from "react-i18next";
import { toast } from "react-toastify";
import SubmitButton from "../../../components/SubmitButton";
import { useDirtyState } from "../../../hooks/useDirtyState";
import { useConfirm } from "../../../hooks/useConfirm";
import { useLicenseQuery } from "../../../hooks/useQueries";
import { useUnsavedChangesGuard } from "../../../hooks/useUnsavedChangesGuard";
import { useSaveGradesMutation } from "../hooks/useGradeQueries";
import {
    attendedRows,
    GradeFormRow,
    gradesErrors,
    gradesForm,
    gradesPayload,
    isExamCandidate,
    mayExamine,
    stepPath,
} from "../utils/Attendance";
import { AttendanceOverviewType, AttendanceRowType, MAX_GRADE, MIN_GRADE } from "../utils/Grades";
import { errorMessages } from "../../../lib/errors";
import AttendancePage from "./AttendancePage";
import NotesModal from "./NotesModal";
import { CandidateRow, RefereeRow, RowProps } from "./GradeRows";

function GradesContent({ data }: { data: AttendanceOverviewType }) {
    const { t } = useTranslation(["grades", "accounts", "common", "user"]);
    const competition = data.competition;
    const licenseQuery = useLicenseQuery();
    const licenses = licenseQuery.data ?? [];
    const [form, setForm] = useState(() => gradesForm(data));
    const [errors, setErrors] = useState<string[]>([]);
    const [notesFor, setNotesFor] = useState<number | null>(null);
    const { confirm, choose, dialog } = useConfirm();
    const { dirty, markSaved } = useDirtyState(gradesPayload(data, form));
    const mutation = useSaveGradesMutation(competition.id, competition.event);
    useUnsavedChangesGuard(dirty, confirm, {
        choose,
        label: (pathname) =>
            pathname === stepPath(competition.id, "attendance")
                ? t("step.saveAndOpen")
                : t("common:unsaved.saveAndLeave"),
        save: persist,
    });

    const rows = attendedRows(data);
    const referees = rows.filter((row) => !isExamCandidate(row));
    const candidates = rows.filter(isExamCandidate);
    const entryOf = (application: number) => form.find((entry) => entry.application === application)!;
    const busy = mutation.isPending;

    function change(application: number, patch: Partial<GradeFormRow>) {
        setForm((current) => current.map((r) => (r.application === application ? { ...r, ...patch } : r)));
    }

    function rowProps(row: AttendanceRowType): RowProps {
        return {
            row,
            entry: entryOf(row.application),
            examiner: mayExamine(data, row, entryOf(row.application).exam.license),
            licenses,
            disabled: busy,
            onChange: (patch) => change(row.application, patch),
            onNotes: () => setNotesFor(row.application),
        };
    }

    function save(e: FormEvent) {
        e.preventDefault();
        persist();
    }

    /** Save the grades; tells whether they were saved. */
    async function persist(): Promise<boolean> {
        const problems = gradesErrors(data, form);
        if (problems.length) {
            setErrors(problems);
            return false;
        }
        try {
            const result = await mutation.mutateAsync(gradesPayload(data, form));
            setErrors([]);
            const fresh = gradesForm(result);
            setForm(fresh);
            markSaved(gradesPayload(result, fresh));
            toast.success(t("step.saved"));
            return true;
        } catch (error) {
            setErrors(errorMessages(error, t("step.saveFailed")));
            return false;
        }
    }

    if (rows.length === 0) {
        return (
            <p className="text-body-secondary">
                {t("step.nobody")}{" "}
                {data.can_confirm_attendance ? (
                    <Link to={stepPath(competition.id, "attendance")}>{t("step.confirmFirst")}</Link>
                ) : (
                    t("step.waitForAttendance")
                )}
            </p>
        );
    }

    const notesRow = notesFor !== null ? rows.find((r) => r.application === notesFor) : undefined;
    return (
        <>
            <Form onSubmit={save} noValidate>
                {dialog}
                {licenseQuery.isError && (
                    <Alert variant="warning" className="d-flex flex-wrap align-items-center gap-2">
                        <span className="me-auto">{t("step.licensesFailed")}</span>
                        <Button variant="outline-danger" size="sm" onClick={() => licenseQuery.refetch()}>
                            {t("common:actions.tryAgain")}
                        </Button>
                    </Alert>
                )}
                <p className="text-body-secondary" id="grades-help">
                    {t("step.help", { min: MIN_GRADE, max: MAX_GRADE })}
                    {competition.days > 1 && ` ${t("step.helpDays", { count: competition.days })}`} {t("step.helpKeys")}
                </p>
                {referees.length > 0 && (
                    <section aria-labelledby="grades-referees" className="mb-4">
                        <h2 id="grades-referees" className="h5">
                            {t("step.referees")}
                        </h2>
                        <Table size="sm" hover responsive className="align-middle mb-0">
                            <thead>
                                <tr>
                                    <th>{t("attendanceStep.referee")}</th>
                                    <th>{t("user:exams.grade")}</th>
                                    <th className="text-end">{t("step.notes")}</th>
                                </tr>
                            </thead>
                            <tbody>
                                {referees.map((row) => (
                                    <RefereeRow key={row.application} {...rowProps(row)} />
                                ))}
                            </tbody>
                        </Table>
                    </section>
                )}
                {candidates.length > 0 && (
                    <section aria-labelledby="grades-candidates" className="mb-4">
                        <h2 id="grades-candidates" className="h5">
                            {t("step.candidates")}
                        </h2>
                        <Table size="sm" hover responsive className="align-middle mb-0">
                            <thead>
                                <tr>
                                    <th>{t("step.candidate")}</th>
                                    <th>{t("user:exams.grade")}</th>
                                    <th>{t("step.examResult")}</th>
                                    <th className="text-end">{t("step.notes")}</th>
                                </tr>
                            </thead>
                            <tbody>
                                {candidates.map((row) => (
                                    <CandidateRow key={row.application} {...rowProps(row)} />
                                ))}
                            </tbody>
                        </Table>
                    </section>
                )}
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
                <div className="d-flex flex-wrap gap-2">
                    {data.can_confirm_attendance && (
                        <Link to={stepPath(competition.id, "attendance")} className="btn btn-outline-secondary">
                            {t("step.back")}
                        </Link>
                    )}
                    <SubmitButton busy={busy} busyLabel={t("common:saving")}>
                        {t("step.submit")}
                    </SubmitButton>
                </div>
            </Form>
            <FeedbackList filter={{ event: data.competition.event }} />
            {/* Outside the form: the modal's own form would submit it too. */}
            {notesRow && (
                <NotesModal
                    row={notesRow}
                    entry={entryOf(notesRow.application)}
                    canEditAdminNote={data.can_edit_admin_note && !notesRow.locked}
                    licenses={licenses}
                    examinable={data.examinable_licenses}
                    onHide={() => setNotesFor(null)}
                    onApply={(entry) => {
                        change(notesRow.application, entry);
                        setNotesFor(null);
                    }}
                />
            )}
        </>
    );
}

/** Step 2: the grades of those who attended and the exam results. */
function GradesStep({ pk }: { pk: number }) {
    return (
        <AttendancePage pk={pk} step="grades">
            {(data) => <GradesContent key={data.competition.id} data={data} />}
        </AttendancePage>
    );
}

export default GradesStep;
