import ModalHeader from "../../../components/ModalHeader";
import { useState } from "react";
import { Alert, Button, Form, Modal } from "react-bootstrap";
import { useTranslation } from "react-i18next";
import { toast } from "react-toastify";
import MultiSelectDropdown from "../../../components/MultiSelectDropdown";
import LoadingIndicator from "../../../components/LoadingIndicator";
import SubmitButton from "../../../components/SubmitButton";
import { useLicenseQuery } from "../../../hooks/useQueries";
import { useApproveAccountMutation, useGroupsQuery } from "../hooks/useAccountQueries";
import { PendingAccountType } from "../utils/Accounts";
import { fieldErrors } from "../../../lib/errors";
import { ExamRow, examsIncomplete, heldExaminations } from "../utils/HeldExams";
import HeldExamsFields from "./HeldExamsFields";

type Props = { account: PendingAccountType; show: boolean; onHide: () => void };

/**
 * Approve a registration: optionally assign groups and record examinations
 * the person already passed. The person then gets an e-mail with a link.
 */
function ApproveModal({ account, show, onHide }: Props) {
    const { t } = useTranslation(["accounts", "common"]);
    const groups = useGroupsQuery(show);
    const licenses = useLicenseQuery();
    const [selectedGroups, setSelectedGroups] = useState<number[]>([]);
    const [rows, setRows] = useState<ExamRow[]>([]);
    const [errors, setErrors] = useState<string[]>([]);
    const name = `${account.first_name} ${account.last_name}`.trim() || account.username;

    const mutation = useApproveAccountMutation(account.id, {
        onSuccess: () => {
            toast.success(t("approve.done", { name }));
            onHide();
        },
        onError: (error) => setErrors(Object.values(fieldErrors(error)).flat()),
    });

    const incomplete = examsIncomplete(rows);

    /** The next approval starts afresh. */
    function reset() {
        setRows([]);
        setSelectedGroups([]);
        setErrors([]);
    }

    return (
        <Modal show={show} onHide={onHide} onExited={reset} size="lg" aria-labelledby={`approve-title-${account.id}`}>
            <ModalHeader closeButton>
                <Modal.Title id={`approve-title-${account.id}`} as="h2" className="h5">
                    {t("approve.title", { name })}
                </Modal.Title>
            </ModalHeader>
            <Modal.Body>
                {errors.map((message) => (
                    <Alert key={message} variant="danger">
                        {message}
                    </Alert>
                ))}
                <Form.Group className="mb-4">
                    <Form.Label htmlFor={`approve-groups-${account.id}`}>{t("approve.groups")}</Form.Label>
                    {groups.isLoading ? (
                        <LoadingIndicator center={false} />
                    ) : groups.isError ? (
                        <Alert variant="warning" className="mb-0">
                            {t("approve.groupsFailed")}
                        </Alert>
                    ) : (
                        <MultiSelectDropdown
                            id={`approve-groups-${account.id}`}
                            options={(groups.data ?? []).map((g) => ({ value: g.id, label: g.name }))}
                            selected={selectedGroups}
                            onChange={setSelectedGroups}
                            placeholder={t("approve.noGroups")}
                        />
                    )}
                </Form.Group>
                <h3 className="h6">{t("approve.exams")}</h3>
                <HeldExamsFields rows={rows} onChange={setRows} licenses={licenses.data} failed={licenses.isError} />
            </Modal.Body>
            <Modal.Footer>
                {incomplete && (
                    <Form.Text id={`approve-hint-${account.id}`} className="me-auto">
                        {t("approve.examsIncomplete")}
                    </Form.Text>
                )}
                <Button variant="secondary" onClick={onHide}>
                    {t("common:actions.cancel")}
                </Button>
                <SubmitButton
                    type="button"
                    variant="success"
                    disabled={incomplete}
                    busy={mutation.isPending}
                    busyLabel={t("approve.approving")}
                    onClick={() => mutation.mutate({ groups: selectedGroups, examinations: heldExaminations(rows) })}
                    aria-describedby={incomplete ? `approve-hint-${account.id}` : undefined}
                >
                    <i className="bi bi-check-lg me-1" aria-hidden="true" /> {t("approve.submit")}
                </SubmitButton>
            </Modal.Footer>
        </Modal>
    );
}

export default ApproveModal;
