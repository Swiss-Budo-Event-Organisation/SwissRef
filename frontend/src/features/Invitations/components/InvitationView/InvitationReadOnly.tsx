import { Alert, Card } from "react-bootstrap";
import { useTranslation } from "react-i18next";
import BackButton from "../../../../components/BackButton";
import { extractDay, formatDateTime, formatTimeRange } from "../../../../lib/helper";
import { ReadOnlyInvitationTextType, ReadOnlyInvitationType } from "../../utils/Invitation";

function Invitation({ id, title, invitation }: { id: string; title: string; invitation: ReadOnlyInvitationTextType }) {
    const { t } = useTranslation("invitations");
    return (
        <Card className="mb-3 shadow-sm" as="section" aria-labelledby={id}>
            <Card.Header>
                <h2 className="h6 mb-0" id={id}>
                    {title}
                </h2>
            </Card.Header>
            <Card.Body>
                <h3 className="h6">{invitation.subject}</h3>
                {invitation.message && <p className="text-pre-line">{invitation.message}</p>}
                <h3 className="h6">{t("readOnly.referees")}</h3>
                {invitation.groups.map((group) => (
                    <div key={group.role} className="small mb-2">
                        <div id={`${id}-${group.role}`} className="fw-semibold">
                            {group.label}
                        </div>
                        <ul className="mb-0" aria-labelledby={`${id}-${group.role}`}>
                            {group.referees.map((name, index) => (
                                // Two referees may share a name.
                                <li key={`${index}-${name}`}>{name}</li>
                            ))}
                        </ul>
                    </div>
                ))}
            </Card.Body>
        </Card>
    );
}

/** The draft and the invitation sent last, for the viewers of a category. */
function InvitationReadOnly({ data }: { data: ReadOnlyInvitationType }) {
    const { t } = useTranslation(["invitations", "common"]);
    const { competition, draft, last_sent } = data;
    return (
        <div className="mb-5">
            <BackButton fallback={`/events/${competition.event}`} />
            <h1 className="mb-1">{t("common:titles.invitation")}</h1>
            <p className="text-body-secondary">
                <strong className="text-body">{competition.event_name}</strong>, {extractDay(competition.start)},{" "}
                {formatTimeRange(competition.start, competition.end)}, {competition.location}
            </p>
            <Alert variant="info">{t("readOnly.note")}</Alert>
            {draft && <Invitation id="draft" title={t("readOnly.draft")} invitation={draft} />}
            {last_sent?.sent && (
                <Invitation
                    id="sent"
                    title={t("readOnly.sent", { date: formatDateTime(last_sent.sent) })}
                    invitation={last_sent}
                />
            )}
            {!draft && !last_sent && <p role="status">{t("readOnly.none")}</p>}
        </div>
    );
}

export default InvitationReadOnly;
