import { useId, useState } from "react";
import { Button } from "react-bootstrap";
import { useTranslation } from "react-i18next";
import { Link } from "react-router-dom";
import { formatDate } from "../../../lib/helper";
import { FeedbackEntries } from "../../Feedback/components/FeedbackList";
import { FeedbackType } from "../../Feedback/utils/Feedback";
import { GradeEntry } from "../utils/History";
import GradeSummary from "./GradeSummary";

/** The contest feedback of one event, closed until asked for. */
function EventFeedback({ entries, title }: { entries: FeedbackType[]; title: string }) {
    const { t } = useTranslation(["grades", "feedback"]);
    const [open, setOpen] = useState(false);
    const id = useId();
    return (
        <div className="small">
            <Button
                variant="link"
                size="sm"
                className="p-0 text-decoration-none"
                aria-expanded={open}
                aria-controls={id}
                onClick={() => setOpen(!open)}
            >
                <i className={`bi bi-chevron-${open ? "down" : "right"} me-1`} aria-hidden="true" />
                {`${t("feedback:title")} (${entries.length})`}
                <span className="visually-hidden"> {t("history.feedbackFor", { title })}</span>
            </Button>
            <div id={id} className="ps-3">
                {open && <FeedbackEntries entries={entries} ownEntry />}
            </div>
        </div>
    );
}

/**
 * One of the user's own grades, with the notes they may read and their
 * personal note, and the feedback of its event. An event with feedback but no
 * grade says so.
 */
function OwnGradeItem({ entry }: { entry: GradeEntry }) {
    const { t } = useTranslation(["grades", "user"]);
    const { grade, feedback } = entry;
    const title = entry.eventName ?? t("user:exams.examinationTitle");
    const heading =
        entry.event !== null ? (
            <Link to={`/events/${entry.event}`} className="fw-semibold">
                {entry.eventName}
            </Link>
        ) : (
            <span className="fw-semibold">{title}</span>
        );
    return (
        <li className="border-bottom py-2">
            {grade ? (
                <GradeSummary grade={grade} title={title} showDate heading={heading} />
            ) : (
                <div className="d-flex flex-wrap align-items-baseline column-gap-3">
                    <div className="me-auto text-break">
                        <span className="me-1">{heading}</span>{" "}
                        <span className="text-body-secondary small text-nowrap">
                            {formatDate(new Date(entry.date))}
                        </span>
                    </div>
                    <span className="text-body-secondary small text-nowrap ms-auto">{t("history.noGrade")}</span>
                </div>
            )}
            {feedback.length > 0 && <EventFeedback entries={feedback} title={title} />}
        </li>
    );
}

export default OwnGradeItem;
