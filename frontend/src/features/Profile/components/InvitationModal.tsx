import ModalHeader from "../../../components/ModalHeader";
import { Alert, Button, Modal } from "react-bootstrap";
import { Trans, useTranslation } from "react-i18next";
import LoadError from "../../../components/LoadError";
import LoadingIndicator from "../../../components/LoadingIndicator";
import { extractDay, extractTime, formatTimeRange } from "../../../lib/helper";
import { useReceivedInvitationQuery } from "../hooks/useUserQueries";
import { ReceivedInvitationType } from "../utils/User";

function InvitationContent({ invitation }: { invitation: ReceivedInvitationType }) {
    const { t } = useTranslation(["user", "accounts", "common"]);
    const invited = invitation.groups.reduce((sum, group) => sum + group.referees.length, 0);
    return (
        <>
            <p className="text-body-secondary small mb-3">
                {t(invitation.sender ? "invitation.sentBy" : "invitation.sent", {
                    day: extractDay(invitation.sent),
                    time: extractTime(invitation.sent),
                    sender: invitation.sender,
                })}
            </p>
            {invitation.is_update && (
                <Alert variant="info" className="py-2">
                    {t("invitation.update")}
                </Alert>
            )}
            {invitation.message && <p className="text-pre-line">{invitation.message}</p>}
            <h3 className="h6 mb-1">{invitation.event_name}</h3>
            <dl className="row small mb-3">
                <dt className="col-3 fw-normal text-body-secondary">{t("accounts:exams.date")}</dt>
                <dd className="col-9 mb-1">
                    {extractDay(invitation.start)}, {formatTimeRange(invitation.start, invitation.end)}
                </dd>
                <dt className="col-3 fw-normal text-body-secondary">{t("historic.location")}</dt>
                <dd className="col-9 mb-1">
                    {invitation.location}, {invitation.address}
                </dd>
                {invitation.info && (
                    <>
                        <dt className="col-3" />
                        <dd className="col-9 mb-1">{invitation.info}</dd>
                    </>
                )}
            </dl>
            <p className="mb-3">
                <Trans
                    t={t}
                    i18nKey="invitation.role"
                    values={{ role: invitation.role_display }}
                    components={{ strong: <strong /> }}
                />
            </p>
            <h3 className="h6 mb-1">{t("invitation.invited", { count: invited })}</h3>
            {invitation.groups.map((group) => (
                <div key={group.role} className="small mb-2">
                    <div id={`invited-${group.role}`} className="fw-semibold">
                        {group.label}
                    </div>
                    <ul className="mb-0" aria-labelledby={`invited-${group.role}`}>
                        {group.referees.map((name) => (
                            <li key={name}>{name}</li>
                        ))}
                    </ul>
                </div>
            ))}
        </>
    );
}

type Props = { application: number; show: boolean; onHide: () => void };

/** The invitation sent last for one of the user's applications, read only. */
function InvitationModal({ application, show, onHide }: Props) {
    const { t } = useTranslation(["user", "accounts", "common"]);
    const query = useReceivedInvitationQuery(application, show);
    return (
        <Modal show={show} onHide={onHide} size="lg" scrollable aria-labelledby={`invitation-title-${application}`}>
            <ModalHeader closeButton>
                <Modal.Title id={`invitation-title-${application}`} as="h2" className="h5">
                    {query.data?.subject ?? t("common:titles.invitation")}
                </Modal.Title>
            </ModalHeader>
            <Modal.Body>
                {query.isLoading && <LoadingIndicator />}
                {query.isError && <LoadError message={t("invitation.loadFailed")} onRetry={() => query.refetch()} />}
                {query.data && <InvitationContent invitation={query.data} />}
            </Modal.Body>
            <Modal.Footer>
                <Button variant="secondary" onClick={onHide}>
                    {t("common:actions.close")}
                </Button>
            </Modal.Footer>
        </Modal>
    );
}

export default InvitationModal;
