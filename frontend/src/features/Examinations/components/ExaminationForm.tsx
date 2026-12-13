import { FormEvent, useMemo, useRef, useState } from "react";
import { Alert, Col, Form, Row } from "react-bootstrap";
import { useTranslation } from "react-i18next";
import { Link, useNavigate } from "react-router-dom";
import { toast } from "react-toastify";
import FormField from "../../../components/FormField";
import LoadingIndicator from "../../../components/LoadingIndicator";
import SubmitButton from "../../../components/SubmitButton";
import { useDebounce } from "../../../hooks/useDebounce";
import { useFocusOnError } from "../../../hooks/useFocusOnError";
import { useLicenseQuery, useRefereesQuery } from "../../../hooks/useQueries";
import { FieldErrors, fieldErrors } from "../../../lib/errors";
import { usePastEventsQuery } from "../../Events/hooks/useEventsQueries";
import { formatDate } from "../../../lib/helper";
import { useCreateExaminationMutation, useExaminationOptionsQuery } from "../hooks/useExaminationQueries";

/** The day of the browser as YYYY-MM-DD, the latest day an exam may have. */
function today(): string {
    const now = new Date();
    const month = String(now.getMonth() + 1).padStart(2, "0");
    return `${now.getFullYear()}-${month}-${String(now.getDate()).padStart(2, "0")}`;
}

/** The local day of a date and time as YYYY-MM-DD, at most today. */
function dayOf(moment: string): string {
    const day = new Date(moment);
    const month = String(day.getMonth() + 1).padStart(2, "0");
    const text = `${day.getFullYear()}-${month}-${String(day.getDate()).padStart(2, "0")}`;
    return text > today() ? today() : text;
}

/**
 * Records an examination: the candidate, the license, the date, who
 * examined and the result, and a grade with its notes if there is one. The
 * licenses offered are those of the user's examiner groups; the server
 * checks them again.
 */
function ExaminationForm() {
    const { t } = useTranslation(["exams", "common"]);
    const options = useExaminationOptionsQuery();
    const licenses = useLicenseQuery();
    const referees = useRefereesQuery(options.data?.can_add === true);
    const create = useCreateExaminationMutation();
    const navigate = useNavigate();
    const [errors, setErrors] = useState<FieldErrors>({});
    const formRef = useRef<HTMLFormElement>(null);
    useFocusOnError(formRef, errors, Object.keys(errors).length > 0);
    // The event the exam was taken at: searched among the events that have started.
    const [date, setDate] = useState(today());
    const [eventSearch, setEventSearch] = useState("");
    const debouncedSearch = useDebounce(eventSearch, "", 400);
    const events = usePastEventsQuery("all", debouncedSearch, undefined, options.data?.can_add === true);
    const eventList = useMemo(() => events.data?.pages.flatMap((page) => page.results) ?? [], [events.data]);
    const examinable = useMemo(() => {
        const ids = options.data?.examinable_licenses ?? [];
        return (licenses.data ?? []).filter((license) => ids.includes(license.id));
    }, [options.data, licenses.data]);

    if (options.isPending) return <LoadingIndicator />;
    if (!options.data?.can_add) return <Alert variant="warning">{t("form.forbidden")}</Alert>;

    async function handleSubmit(event: FormEvent<HTMLFormElement>) {
        event.preventDefault();
        const form = new FormData(event.currentTarget);
        const text = (name: string) => String(form.get(name) ?? "").trim();
        const grade = text("new_grade");
        setErrors({});
        try {
            const created = await create.mutateAsync({
                candidate: Number(text("candidate")),
                license: Number(text("license")),
                chief_examiner: text("chief_examiner") ? Number(text("chief_examiner")) : null,
                date: text("date"),
                event: text("event") ? Number(text("event")) : null,
                passed: text("passed") === "passed",
                new_grade: grade || null,
                new_feedback_note: text("new_feedback_note"),
                new_admin_note: text("new_admin_note"),
            });
            toast.success(t("form.done"));
            navigate(`/exams/${created.id}`);
        } catch (error) {
            setErrors(fieldErrors(error));
        }
    }

    const busy = create.isPending;
    const refereeOptions = (referees.data ?? []).map((referee) => (
        <option key={referee.id} value={referee.id}>
            {referee.name}
        </option>
    ));
    return (
        <Form ref={formRef} onSubmit={handleSubmit} aria-label={t("form.title")} noValidate>
            <p className="text-body-secondary">{t("form.intro")}</p>
            {errors.general?.map((message) => (
                <Alert key={message} variant="danger" tabIndex={-1} data-error-summary>
                    {message}
                </Alert>
            ))}
            {(referees.isError || licenses.isError) && <Alert variant="warning">{t("form.lookupFailed")}</Alert>}
            <Row xs={1} md={2}>
                <FormField id="exam-candidate" label={t("columns.candidate")} errors={errors.candidate} required>
                    <Form.Select
                        name="candidate"
                        required
                        defaultValue=""
                        isInvalid={Boolean(errors.candidate)}
                        disabled={busy}
                    >
                        <option value="">{t("common:select.choose")}</option>
                        {refereeOptions}
                    </Form.Select>
                </FormField>
                <FormField id="exam-license" label={t("columns.license")} errors={errors.license} required>
                    <Form.Select
                        name="license"
                        required
                        defaultValue=""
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
                    <Form.Control
                        type="date"
                        name="date"
                        required
                        max={today()}
                        value={date}
                        onChange={(e) => setDate(e.target.value)}
                        isInvalid={Boolean(errors.date)}
                        disabled={busy}
                    />
                </FormField>
                <FormField id="exam-event" label={t("columns.event")} errors={errors.event} help={t("form.eventHelp")}>
                    <Form.Select
                        name="event"
                        defaultValue=""
                        isInvalid={Boolean(errors.event)}
                        disabled={busy}
                        onChange={(e) => {
                            // Choosing an event takes over its day, but never one in the future.
                            const chosen = eventList.find((event) => String(event.id) === e.target.value);
                            if (chosen) setDate(dayOf(chosen.start));
                        }}
                    >
                        <option value="">{t("form.noEvent")}</option>
                        {eventList.map((event) => (
                            <option key={event.id} value={event.id}>
                                {event.name} ({formatDate(event.start)})
                            </option>
                        ))}
                    </Form.Select>
                </FormField>
                <Form.Group as={Col} className="mb-3" controlId="exam-event-search">
                    <Form.Label>{t("form.eventSearch")}</Form.Label>
                    <Form.Control
                        type="search"
                        value={eventSearch}
                        placeholder={t("form.eventSearchPlaceholder")}
                        onChange={(e) => setEventSearch(e.target.value.trimStart())}
                        disabled={busy}
                    />
                </Form.Group>
                <FormField id="exam-examiner" label={t("columns.examiner")} errors={errors.chief_examiner}>
                    <Form.Select
                        name="chief_examiner"
                        defaultValue=""
                        isInvalid={Boolean(errors.chief_examiner)}
                        disabled={busy}
                    >
                        <option value="">{t("form.noExaminer")}</option>
                        {refereeOptions}
                    </Form.Select>
                </FormField>
                <FormField id="exam-passed" label={t("columns.result")} errors={errors.passed} required>
                    <Form.Select name="passed" defaultValue="passed" isInvalid={Boolean(errors.passed)} disabled={busy}>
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
                    <Form.Control as="textarea" rows={3} name="new_feedback_note" disabled={busy} />
                </FormField>
                <FormField
                    id="exam-admin-note"
                    label={t("columns.adminNote")}
                    errors={errors.new_admin_note}
                    help={t("form.adminNoteHelp")}
                >
                    <Form.Control as="textarea" rows={3} name="new_admin_note" disabled={busy} />
                </FormField>
            </Row>
            {errors.grade && (
                <Alert variant="danger" tabIndex={-1} data-error-summary>
                    {errors.grade.join(" ")}
                </Alert>
            )}
            <div className="d-flex flex-wrap gap-2">
                <Link to="/exams" className="btn btn-secondary">
                    {t("common:actions.cancel")}
                </Link>
                <SubmitButton busy={busy} busyLabel={t("common:saving")}>
                    {t("form.submit")}
                </SubmitButton>
            </div>
        </Form>
    );
}

export default ExaminationForm;
