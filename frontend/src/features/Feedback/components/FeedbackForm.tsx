import { FormEvent, useRef, useState } from "react";
import { Alert, Col, Form, Row, ToggleButton } from "react-bootstrap";
import { useTranslation } from "react-i18next";
import { useQuery } from "@tanstack/react-query";
import { toast } from "react-toastify";
import BackButton from "../../../components/BackButton";
import ErrorSummary from "../../../components/ErrorSummary";
import QueryStatus from "../../../components/QueryStatus";
import SubmitButton from "../../../components/SubmitButton";
import { useConfirm } from "../../../hooks/useConfirm";
import { useFocusOnError } from "../../../hooks/useFocusOnError";
import { useUnsavedChangesGuard } from "../../../hooks/useUnsavedChangesGuard";
import { useRecordTitle } from "../../../layouts/usePageTitle";
import { extractDay, uuid } from "../../../lib/helper";
import type { FieldErrors } from "../../../lib/errors";
import { queryKeys } from "../../../lib/queryKeys";
import { CRITERIA, FeedbackFormType, getFeedbackForm, Ratings } from "../utils/Feedback";
import { pendingFeedback, queueFeedback, sendFeedback } from "../utils/Outbox";
import OutboxNotice from "./OutboxNotice";
import RatingSlider from "./RatingSlider";

const NO_CONTEST = { contest_number: "", contest_label: "", comment: "" };

/** The number typed in a field, null if it is empty or no positive whole number. */
const number = (text: string) => (/^\d{1,4}$/.test(text.trim()) ? Number(text) : null);

function Content({ data }: { data: FeedbackFormType }) {
    const { t } = useTranslation(["feedback", "common"]);
    useRecordTitle(data.event_name);
    const [referee, setReferee] = useState<number | null>(null);
    const [mat, setMat] = useState("");
    const [contest, setContest] = useState(NO_CONTEST);
    const [ratings, setRatings] = useState<Ratings>({});
    const [errors, setErrors] = useState<FieldErrors>({});
    const [saving, setSaving] = useState(false);
    const formRef = useRef<HTMLFormElement>(null);
    useFocusOnError(formRef, errors, Object.keys(errors).length > 0);
    const rated = CRITERIA.filter(({ name }) => ratings[name] !== undefined).length;
    const { confirm, dialog } = useConfirm();
    useUnsavedChangesGuard(rated > 0 || contest.comment !== "", confirm);

    async function save(event: FormEvent) {
        event.preventDefault();
        const chosen = data.referees.find((option) => option.id === referee);
        const problems: FieldErrors = {};
        if (!chosen) problems.referee = [t("refereeRequired")];
        if (rated === 0 && !contest.comment.trim()) problems.general = [t("nothingRated")];
        for (const [field, text] of [
            ["mat", mat],
            ["contest_number", contest.contest_number],
        ]) {
            if (text.trim() && number(text) === null) problems[field] = [t(`${field as "mat"}Invalid`)];
        }
        setErrors(problems);
        if (!chosen || Object.keys(problems).length > 0) return;

        const clientId = uuid();
        queueFeedback({
            referee: chosen.name,
            input: {
                ...ratings,
                client_id: clientId,
                competition: data.competition,
                referee: chosen.id,
                mat: number(mat),
                contest_number: number(contest.contest_number),
                contest_label: contest.contest_label.trim(),
                comment: contest.comment.trim(),
            },
        });
        // The entry is kept now, so the form is free for the next contest of the same referee.
        setRatings({});
        setContest(NO_CONTEST);
        setSaving(true);
        await sendFeedback();
        setSaving(false);
        const kept = pendingFeedback().find((entry) => entry.input.client_id === clientId);
        if (!kept) toast.success(t("saved", { referee: chosen.name }));
        else if (!kept.error) toast.warning(t("savedOnDevice"));
        window.scrollTo({ top: 0 });
    }

    const field = (name: keyof typeof NO_CONTEST) => ({
        value: contest[name],
        onChange: (event: { target: { value: string } }) =>
            setContest((current) => ({ ...current, [name]: event.target.value })),
    });

    return (
        <>
            <BackButton fallback={`/events/${data.event}`} />
            <h1 className="mb-1">{t("title")}</h1>
            <p className="mb-3">
                {data.event_name}, {extractDay(data.start)}
            </p>
            <OutboxNotice />
            <Form ref={formRef} noValidate onSubmit={save}>
                <ErrorSummary messages={errors.general} />
                <fieldset className="mb-3">
                    <legend className="h2 h5">{t("referee")}</legend>
                    {errors.referee && (
                        <Alert variant="danger" tabIndex={-1} data-error-summary>
                            {errors.referee}
                        </Alert>
                    )}
                    {data.referees.length === 0 ? (
                        <p className="text-body-secondary">{t("noReferees")}</p>
                    ) : (
                        <div className="d-flex flex-wrap gap-2">
                            {data.referees.map((option) => (
                                <ToggleButton
                                    key={option.id}
                                    type="radio"
                                    name="referee"
                                    id={`referee-${option.id}`}
                                    value={option.id}
                                    variant="outline-primary"
                                    className="rounded-pill"
                                    checked={referee === option.id}
                                    onChange={() => setReferee(option.id)}
                                >
                                    {option.name}
                                </ToggleButton>
                            ))}
                        </div>
                    )}
                </fieldset>
                <h2 className="h5">{t("contest")}</h2>
                <Row className="g-2 mb-3">
                    <Col xs={6} md={2}>
                        <Form.Group controlId="mat">
                            <Form.Label>{t("mat")}</Form.Label>
                            <Form.Control
                                inputMode="numeric"
                                value={mat}
                                onChange={(e) => setMat(e.target.value)}
                                isInvalid={!!errors.mat}
                            />
                            <Form.Control.Feedback type="invalid">{errors.mat}</Form.Control.Feedback>
                        </Form.Group>
                    </Col>
                    <Col xs={6} md={2}>
                        <Form.Group controlId="contest_number">
                            <Form.Label>{t("contestNumber")}</Form.Label>
                            <Form.Control
                                inputMode="numeric"
                                {...field("contest_number")}
                                isInvalid={!!errors.contest_number}
                            />
                            <Form.Control.Feedback type="invalid">{errors.contest_number}</Form.Control.Feedback>
                        </Form.Group>
                    </Col>
                    <Col xs={12} md={8}>
                        <Form.Group controlId="contest_label">
                            <Form.Label>{t("description")}</Form.Label>
                            <Form.Control maxLength={100} {...field("contest_label")} />
                            <Form.Text>{t("descriptionHelp")}</Form.Text>
                        </Form.Group>
                    </Col>
                </Row>
                <h2 className="h5">{t("ratings")}</h2>
                <p className="small text-body-secondary">{t("ratingsHelp")}</p>
                <div className="d-grid gap-2 mb-3">
                    {CRITERIA.map((criterion) => (
                        <RatingSlider
                            key={criterion.name}
                            criterion={criterion}
                            value={ratings[criterion.name]}
                            onChange={(value) => setRatings((current) => ({ ...current, [criterion.name]: value }))}
                        />
                    ))}
                </div>
                <Form.Group controlId="comment" className="mb-3">
                    <Form.Label>{t("comment")}</Form.Label>
                    <Form.Control as="textarea" rows={8} maxLength={4000} {...field("comment")} />
                </Form.Group>
                <p className="small text-body-secondary">{t("offlineHelp")}</p>
                <div className="sticky-bottom bg-body border-top py-2">
                    <SubmitButton className="w-100" size="lg" busy={saving} busyLabel={t("common:saving")}>
                        {t("save")}
                    </SubmitButton>
                </div>
            </Form>
            {dialog}
        </>
    );
}

/**
 * The form to give feedback on a referee for one contest of a competition,
 * for the head referees and observers of its event; made for the phone.
 */
function FeedbackForm({ competition }: { competition: number }) {
    const { t } = useTranslation("feedback");
    const query = useQuery({
        queryKey: queryKeys.feedbackForm(competition),
        queryFn: ({ signal }) => getFeedbackForm(competition, signal),
    });
    // A failed reload, e.g. without network, must not take the form away.
    if (query.data) return <Content data={query.data} />;
    return (
        <QueryStatus<FeedbackFormType>
            query={query}
            title={t("title")}
            loadError={t("loadFailed")}
            forbidden={t("forbidden")}
        >
            {(data) => <Content data={data} />}
        </QueryStatus>
    );
}

export default FeedbackForm;
