import DateField from "../../../components/DateField";
import { FormEvent, useMemo, useRef, useState } from "react";
import { Alert, Form, Row } from "react-bootstrap";
import { useTranslation } from "react-i18next";
import { Link, useNavigate } from "react-router-dom";
import { toast } from "react-toastify";
import FormField from "../../../components/FormField";
import LoadingIndicator from "../../../components/LoadingIndicator";
import SearchPicker, { SearchPickerOption } from "../../../components/SearchPicker";
import SubmitButton from "../../../components/SubmitButton";
import { useDebounce } from "../../../hooks/useDebounce";
import { useFocusOnError } from "../../../hooks/useFocusOnError";
import { useLicenseQuery, useRefereeSearchQuery } from "../../../hooks/useQueries";
import { FieldErrors, fieldErrors } from "../../../lib/errors";
import { usePastEventsQuery } from "../../Events/hooks/useEventsQueries";
import { formatDate, invalidDateMessage, isDay, today } from "../../../lib/helper";
import {
    useCreateExaminationMutation,
    useExaminationOptionsQuery,
    useExaminationQuery,
    useUpdateExaminationMutation,
} from "../hooks/useExaminationQueries";
import ErrorSummary from "../../../components/ErrorSummary";
import { MissingAttendance, missingAttendance, NewExamination } from "../utils/Examinations";
import AttendanceDayModal from "./AttendanceDayModal";

/** The local day of a date and time as YYYY-MM-DD, at most today. */
function dayOf(moment: string): string {
    const day = new Date(moment);
    const month = String(day.getMonth() + 1).padStart(2, "0");
    const text = `${day.getFullYear()}-${month}-${String(day.getDate()).padStart(2, "0")}`;
    return text > today() ? today() : text;
}

/**
 * Records an examination, or changes the one with `pk` (the candidate stays): the candidate, the license, the date, who
 * examined and the result, and a grade with its notes if there is one. The
 * licenses offered are those of the user's examiner groups; the server
 * checks them again.
 */
function ExaminationForm({ pk }: { pk?: number }) {
    const { t } = useTranslation(["exams", "common"]);
    const options = useExaminationOptionsQuery();
    const licenses = useLicenseQuery();
    const editing = pk !== undefined;
    const existing = useExaminationQuery(pk ?? 0, editing);
    const exam = existing.data;
    const create = useCreateExaminationMutation();
    const update = useUpdateExaminationMutation(pk ?? 0);
    const navigate = useNavigate();
    const [errors, setErrors] = useState<FieldErrors>({});
    const formRef = useRef<HTMLFormElement>(null);
    useFocusOnError(formRef, errors, Object.keys(errors).length > 0);
    // A grade the server refused until the day of attendance is known.
    const [missing, setMissing] = useState<MissingAttendance | null>(null);
    // The event the exam was taken at: searched among the events that have started.
    const [pickedDate, setDate] = useState<string | null>(null);
    const date = pickedDate ?? exam?.date ?? today();
    // undefined: not changed yet, the exam's own event and examiner stay; null: none.
    const [pickedEvent, setEvent] = useState<SearchPickerOption | null | undefined>(undefined);
    const [eventSearch, setEventSearch] = useState("");
    const debouncedSearch = useDebounce(eventSearch, "", 400);
    const events = usePastEventsQuery(
        "all",
        debouncedSearch,
        undefined,
        debouncedSearch !== "" && options.data?.can_add === true,
    );
    const eventList = useMemo(() => events.data?.pages.flatMap((page) => page.results) ?? [], [events.data]);
    const [pickedExaminer, setExaminer] = useState<SearchPickerOption | null | undefined>(undefined);
    const [examinerSearch, setExaminerSearch] = useState("");
    const debouncedExaminer = useDebounce(examinerSearch, "", 400);
    const [pickedCandidate, setCandidate] = useState<SearchPickerOption | null | undefined>(undefined);
    const [candidateSearch, setCandidateSearch] = useState("");
    const debouncedCandidate = useDebounce(candidateSearch, "", 400);
    const candidates = useRefereeSearchQuery(debouncedCandidate);
    const examiners = useRefereeSearchQuery(debouncedExaminer, true);
    const currentEvent =
        pickedEvent !== undefined
            ? pickedEvent
            : exam?.event != null
              ? { value: exam.event, label: exam.event_name ?? String(exam.event) }
              : null;
    const currentCandidate =
        pickedCandidate !== undefined
            ? pickedCandidate
            : exam
              ? { value: exam.candidate, label: exam.candidate_name ?? String(exam.candidate) }
              : null;
    const currentExaminer =
        pickedExaminer !== undefined
            ? pickedExaminer
            : exam?.chief_examiner != null
              ? { value: exam.chief_examiner, label: exam.chief_examiner_name ?? String(exam.chief_examiner) }
              : null;
    const examinable = useMemo(() => {
        const ids = options.data?.examinable_licenses ?? [];
        return (licenses.data ?? []).filter((license) => ids.includes(license.id));
    }, [options.data, licenses.data]);

    if (options.isPending || (editing && existing.isPending)) return <LoadingIndicator />;
    if (editing && existing.isError) return <Alert variant="warning">{t("notFound")}</Alert>;
    if (editing && !exam?.can_edit) return <Alert variant="warning">{t("form.cannotEdit")}</Alert>;
    if (!options.data?.can_add) return <Alert variant="warning">{t("form.forbidden")}</Alert>;

    async function handleSubmit(event: FormEvent<HTMLFormElement>) {
        event.preventDefault();
        const form = new FormData(event.currentTarget);
        const text = (name: string) => String(form.get(name) ?? "").trim();
        const grade = text("new_grade");
        setErrors({});
        if (text("date") && !isDay(text("date"))) {
            setErrors({ date: [invalidDateMessage()] });
            return;
        }
        let data: NewExamination | Partial<Omit<NewExamination, "candidate">>;
        if (exam) {
            // Only what changed is sent: the grade of an event is not changed here.
            const changes = {
                new_grade: grade || null,
                new_feedback_note: text("new_feedback_note"),
                new_admin_note: text("new_admin_note"),
            };
            const was = {
                new_grade: exam.grade_value ?? null,
                new_feedback_note: exam.feedback_note ?? "",
                new_admin_note: exam.admin_note ?? "",
            };
            const gradeChanges = Object.fromEntries(
                Object.entries(changes).filter(([key, value]) => value !== was[key as keyof typeof was]),
            );
            const newEvent = currentEvent?.value ?? null;
            data = {
                license: Number(text("license")),
                chief_examiner: currentExaminer?.value ?? null,
                date: text("date"),
                ...(newEvent !== exam.event ? { event: newEvent } : {}),
                passed: text("passed") === "passed",
                ...gradeChanges,
            };
        } else {
            data = {
                candidate: currentCandidate?.value ?? 0,
                license: Number(text("license")),
                chief_examiner: currentExaminer?.value ?? null,
                date: text("date"),
                event: currentEvent?.value ?? null,
                passed: text("passed") === "passed",
                new_grade: grade || null,
                new_feedback_note: text("new_feedback_note"),
                new_admin_note: text("new_admin_note"),
            };
        }
        try {
            await send(data);
        } catch (error) {
            const attendance = missingAttendance(error, data);
            if (attendance) setMissing(attendance);
            else setErrors(fieldErrors(error));
        }
    }

    /** Record or change the exam and show it. */
    async function send(data: NewExamination | Partial<Omit<NewExamination, "candidate">>) {
        const saved = exam ? await update.mutateAsync(data) : await create.mutateAsync(data as NewExamination);
        toast.success(t(exam ? "form.changed" : "form.done"));
        navigate(`/exams/${saved.id}`);
    }

    /** The attendance was not given: the grade is discarded, nothing is saved. */
    function discardGrade() {
        setMissing(null);
        const field = formRef.current?.elements.namedItem("new_grade");
        if (field instanceof HTMLInputElement) field.value = exam?.grade_value ?? "";
    }

    const busy = create.isPending || update.isPending;
    return (
        <>
            <Form
                ref={formRef}
                onSubmit={handleSubmit}
                aria-label={editing ? t("form.editTitle") : t("form.title")}
                noValidate
            >
                <p className="text-body-secondary">{editing ? t("form.editIntro") : t("form.intro")}</p>
                <ErrorSummary messages={errors.general} />
                {(candidates.isError || examiners.isError || licenses.isError) && (
                    <Alert variant="warning">{t("form.lookupFailed")}</Alert>
                )}
                <Row xs={1} md={2}>
                    <FormField id="exam-candidate" label={t("columns.candidate")} errors={errors.candidate} required>
                        <SearchPicker
                            options={(candidates.data ?? []).map((referee) => ({
                                value: referee.id,
                                label: referee.name,
                            }))}
                            value={currentCandidate}
                            loading={candidates.isFetching}
                            onQueryChange={setCandidateSearch}
                            onChange={setCandidate}
                            placeholder={t("form.candidateSearchPlaceholder")}
                            disabled={busy || editing}
                        />
                    </FormField>
                    <FormField id="exam-license" label={t("columns.license")} errors={errors.license} required>
                        <Form.Select
                            key={examinable.length ? "loaded" : "loading"}
                            name="license"
                            required
                            defaultValue={exam?.license ?? ""}
                            isInvalid={Boolean(errors.license)}
                            disabled={busy}
                        >
                            <option value="">{t("common:select.choose")}</option>
                            {examinable.map((license) => (
                                <option key={license.id} value={license.id}>
                                    {license.name}
                                </option>
                            ))}
                        </Form.Select>
                    </FormField>
                    <FormField id="exam-date" label={t("columns.date")} errors={errors.date} required>
                        <DateField
                            name="date"
                            max={today()}
                            value={date}
                            onChange={setDate}
                            isInvalid={Boolean(errors.date)}
                            disabled={busy}
                        />
                    </FormField>
                    <FormField
                        id="exam-event"
                        label={t("columns.event")}
                        errors={errors.event}
                        help={t("form.eventHelp")}
                    >
                        <SearchPicker
                            options={eventList.map((event) => ({
                                value: event.id,
                                label: `${event.name} (${formatDate(event.start)})`,
                            }))}
                            value={currentEvent}
                            loading={events.isFetching}
                            onQueryChange={setEventSearch}
                            onChange={(picked) => {
                                setEvent(picked);
                                // Choosing an event takes over its day, but never one in the future.
                                const chosen = eventList.find((event) => event.id === picked?.value);
                                if (chosen) setDate(dayOf(chosen.start));
                            }}
                            placeholder={t("form.eventSearchPlaceholder")}
                            disabled={busy}
                        />
                    </FormField>
                    <FormField
                        id="exam-examiner"
                        label={t("columns.examiner")}
                        errors={errors.chief_examiner}
                        help={t("form.examinerHelp")}
                    >
                        <SearchPicker
                            options={(examiners.data ?? []).map((referee) => ({
                                value: referee.id,
                                label: referee.name,
                            }))}
                            value={currentExaminer}
                            loading={examiners.isFetching}
                            onQueryChange={setExaminerSearch}
                            onChange={setExaminer}
                            placeholder={t("form.examinerSearchPlaceholder")}
                            disabled={busy}
                        />
                    </FormField>
                    <FormField id="exam-passed" label={t("columns.result")} errors={errors.passed} required>
                        <Form.Select
                            name="passed"
                            defaultValue={exam && !exam.passed ? "failed" : "passed"}
                            isInvalid={Boolean(errors.passed)}
                            disabled={busy}
                        >
                            <option value="passed">{t("passed")}</option>
                            <option value="failed">{t("failed")}</option>
                        </Form.Select>
                    </FormField>
                    <FormField
                        id="exam-grade"
                        label={t("columns.grade")}
                        errors={errors.new_grade}
                        help={t("form.gradeHelp")}
                    >
                        <Form.Control
                            type="number"
                            name="new_grade"
                            defaultValue={exam?.grade_value ?? ""}
                            min={1}
                            max={10}
                            step={0.01}
                            inputMode="decimal"
                            isInvalid={Boolean(errors.new_grade)}
                            disabled={busy}
                        />
                    </FormField>
                    <FormField
                        id="exam-feedback"
                        label={t("columns.feedbackNote")}
                        errors={errors.new_feedback_note}
                        help={t("form.feedbackHelp")}
                    >
                        <Form.Control
                            as="textarea"
                            rows={3}
                            name="new_feedback_note"
                            defaultValue={exam?.feedback_note ?? ""}
                            disabled={busy}
                        />
                    </FormField>
                    <FormField
                        id="exam-admin-note"
                        label={t("columns.adminNote")}
                        errors={errors.new_admin_note}
                        help={t("form.adminNoteHelp")}
                    >
                        <Form.Control
                            as="textarea"
                            rows={3}
                            name="new_admin_note"
                            defaultValue={exam?.admin_note ?? ""}
                            disabled={busy}
                        />
                    </FormField>
                </Row>
                {errors.grade && (
                    <Alert variant="danger" tabIndex={-1} data-error-summary>
                        {errors.grade.join(" ")}
                    </Alert>
                )}
                <div className="d-flex flex-wrap gap-2">
                    <Link to={editing ? `/exams/${pk}` : "/exams"} className="btn btn-secondary">
                        {t("common:actions.cancel")}
                    </Link>
                    <SubmitButton busy={busy} busyLabel={t("common:saving")}>
                        {editing ? t("form.save") : t("form.submit")}
                    </SubmitButton>
                </div>
            </Form>
            {/* Outside the form: the modal's own form would submit it too. */}
            {missing && (
                <AttendanceDayModal
                    missing={missing}
                    date={date}
                    busy={busy}
                    onSave={(day) => send({ ...missing.data, attended_competition: day })}
                    onHide={discardGrade}
                />
            )}
        </>
    );
}

export default ExaminationForm;
