import ModalHeader from "../../../components/ModalHeader";
import { FormEvent, useId, useState } from "react";
import { Alert, Button, Form, Modal, Table } from "react-bootstrap";
import { useTranslation } from "react-i18next";
import { toast } from "react-toastify";
import CollapsibleCard from "../../../components/CollapsibleCard";
import FormField from "../../../components/FormField";
import LoadingIndicator from "../../../components/LoadingIndicator";
import SubmitButton from "../../../components/SubmitButton";
import { useRefereesQuery } from "../../../hooks/useQueries";
import { errorMessages } from "../../../lib/errors";
import FurtherRecipients from "../../Invitations/components/InvitationView/FurtherRecipients";
import { useBookingRequestsQuery } from "../hooks/useEventsQueries";
import { downloadBookingCsv, forwardBookingList, stay } from "../utils/Accommodation";

/** Sends the booking list by e-mail to users and further addresses; nothing is saved. */
function ForwardModal({ event, onHide }: { event: number; onHide: () => void }) {
    const { t } = useTranslation(["events", "common"]);
    const titleId = useId();
    const referees = useRefereesQuery();
    const [recipients, setRecipients] = useState<{ users: number[]; emails: string[] }>({ users: [], emails: [] });
    const [message, setMessage] = useState("");
    const [errors, setErrors] = useState<string[]>([]);
    const [busy, setBusy] = useState(false);

    async function submit(e: FormEvent) {
        e.preventDefault();
        if (recipients.users.length === 0 && recipients.emails.length === 0) {
            setErrors([t("booking.noRecipient")]);
            return;
        }
        setBusy(true);
        try {
            const sentTo = await forwardBookingList(event, { ...recipients, message });
            toast.success(t("booking.sent", { count: sentTo.length }));
            onHide();
        } catch (error) {
            setErrors(errorMessages(error, t("booking.sendFailed")));
        } finally {
            setBusy(false);
        }
    }

    return (
        <Modal show onHide={busy ? undefined : onHide} aria-labelledby={titleId}>
            <Form noValidate onSubmit={submit}>
                <ModalHeader closeButton={!busy}>
                    <Modal.Title id={titleId}>{t("booking.sendTitle")}</Modal.Title>
                </ModalHeader>
                <Modal.Body>
                    <p>{t("booking.sendIntro")}</p>
                    {referees.isLoading ? (
                        <LoadingIndicator />
                    ) : (
                        <FurtherRecipients
                            id="booking-user"
                            title={t("booking.recipients")}
                            help={t("booking.recipientsHelp")}
                            users={recipients.users}
                            emails={recipients.emails}
                            onChange={(value) => {
                                setRecipients(value);
                                setErrors([]);
                            }}
                            referees={referees.data ?? []}
                            disabled={busy}
                        />
                    )}
                    <FormField id="booking-message" label={t("booking.message")}>
                        <Form.Control
                            as="textarea"
                            rows={3}
                            value={message}
                            disabled={busy}
                            onChange={(e) => setMessage(e.target.value)}
                        />
                    </FormField>
                    {errors.length > 0 && (
                        <Alert variant="danger" className="mb-0">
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
                    <SubmitButton busy={busy} busyLabel={t("booking.sending")}>
                        <i className="bi bi-envelope" aria-hidden="true" /> {t("booking.send")}
                    </SubmitButton>
                </Modal.Footer>
            </Form>
        </Modal>
    );
}

/**
 * The accommodation requests of the invited referees, for the admins and
 * invitors of the event: as a table, a CSV file or an e-mail. Viewers of a
 * category only get the table.
 */
function BookingList({ event, readOnly = false }: { event: number; readOnly?: boolean }) {
    const { t } = useTranslation(["events", "common"]);
    const [open, setOpen] = useState(true);
    const [forwarding, setForwarding] = useState(false);
    const [downloading, setDownloading] = useState(false);
    const query = useBookingRequestsQuery(event, open);
    const requests = query.data ?? [];

    async function download() {
        setDownloading(true);
        try {
            await downloadBookingCsv(event);
        } catch {
            toast.error(t("booking.downloadFailed"));
        } finally {
            setDownloading(false);
        }
    }

    return (
        <div className="mt-4">
            <CollapsibleCard title={t("booking.title")} open={open} onToggle={setOpen}>
                <p className="text-body-secondary">{t("booking.intro")}</p>
                {query.isLoading ? (
                    <LoadingIndicator />
                ) : query.isError ? (
                    <Alert variant="danger">{t("booking.loadFailed")}</Alert>
                ) : requests.length === 0 ? (
                    <p role="status">{t("booking.none")}</p>
                ) : (
                    <Table responsive size="sm" className="align-middle">
                        <thead>
                            <tr>
                                <th scope="col">{t("booking.referee")}</th>
                                <th scope="col">{t("booking.accommodation")}</th>
                                <th scope="col">{t("booking.stay")}</th>
                                <th scope="col">{t("request.remark")}</th>
                            </tr>
                        </thead>
                        <tbody>
                            {requests.map((r) => (
                                <tr key={r.id}>
                                    <th scope="row" className="fw-normal">
                                        {r.name}
                                    </th>
                                    <td>
                                        {r.accommodation_name}
                                        <span className="text-body-secondary"> · {r.type_display}</span>
                                    </td>
                                    <td>{stay(r)}</td>
                                    <td className="text-break">{r.remark}</td>
                                </tr>
                            ))}
                        </tbody>
                    </Table>
                )}
                {!readOnly && (
                    <div className="d-flex flex-wrap gap-2">
                        <SubmitButton
                            type="button"
                            variant="outline-primary"
                            busy={downloading}
                            busyLabel={t("booking.downloading")}
                            onClick={download}
                        >
                            <i className="bi bi-download" aria-hidden="true" /> {t("booking.download")}
                        </SubmitButton>
                        <Button variant="outline-primary" onClick={() => setForwarding(true)}>
                            <i className="bi bi-envelope" aria-hidden="true" /> {t("booking.sendByEmail")}
                        </Button>
                    </div>
                )}
                {forwarding && <ForwardModal event={event} onHide={() => setForwarding(false)} />}
            </CollapsibleCard>
        </div>
    );
}

export default BookingList;
