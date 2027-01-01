import { FormEvent, useState } from "react";
import { Alert, Button, Form, Modal } from "react-bootstrap";
import { useTranslation } from "react-i18next";
import ModalHeader from "../../../components/ModalHeader";
import SubmitButton from "../../../components/SubmitButton";
import { errorMessages } from "../../../lib/errors";
import { formatDateTime } from "../../../lib/helper";
import { MissingAttendance } from "../utils/Examinations";

type Props = {
    missing: MissingAttendance;
    /** The day of the exam (YYYY-MM-DD), offered first. */
    date: string;
    busy: boolean;
    /** Saves with the chosen day recorded as attended; rejects if it fails. */
    onSave: (day: number) => Promise<void>;
    onHide: () => void;
};

/** Asks which day the candidate attended, before their grade for the event is saved. */
function AttendanceDayModal({ missing, date, busy, onSave, onHide }: Props) {
    const { t } = useTranslation(["exams", "common"]);
    const { days } = missing;
    const [day, setDay] = useState(() => {
        const first =
            days.find((d) => new Date(d.start).toLocaleDateString("sv-SE") === date) ??
            (days.length === 1 ? days[0] : undefined);
        return first ? String(first.id) : "";
    });
    const [errors, setErrors] = useState<string[]>([]);

    async function save(e: FormEvent) {
        e.preventDefault();
        setErrors([]);
        try {
            await onSave(Number(day));
        } catch (error) {
            setErrors(errorMessages(error, t("common:errors.tryAgain")));
        }
    }

    return (
        <Modal show onHide={onHide} aria-labelledby="attendance-day-title">
            <Form onSubmit={save}>
                <ModalHeader closeButton>
                    <Modal.Title id="attendance-day-title" as="h2" className="h5">
                        {t("attendance.title")}
                    </Modal.Title>
                </ModalHeader>
                <Modal.Body>
                    <p>{missing.message}</p>
                    <Form.Group controlId="attendance-day">
                        <Form.Label>{t("attendance.day")}</Form.Label>
                        <Form.Select required value={day} onChange={(e) => setDay(e.target.value)}>
                            <option value="">{t("common:select.choose")}</option>
                            {days.map((d) => (
                                <option key={d.id} value={d.id}>
                                    {formatDateTime(d.start)}
                                </option>
                            ))}
                        </Form.Select>
                    </Form.Group>
                    {errors.length > 0 && (
                        <Alert variant="danger" role="alert" className="py-2 mt-3 mb-0">
                            {errors.join(" ")}
                        </Alert>
                    )}
                </Modal.Body>
                <Modal.Footer>
                    <Button variant="secondary" onClick={onHide}>
                        {t("common:actions.cancel")}
                    </Button>
                    <SubmitButton busy={busy} busyLabel={t("common:saving")} disabled={!day}>
                        {t("attendance.save")}
                    </SubmitButton>
                </Modal.Footer>
            </Form>
        </Modal>
    );
}

export default AttendanceDayModal;
