import BackButton from "../../../../components/BackButton";
import { useRecordTitle } from "../../../../layouts/usePageTitle";
import AuditLog from "../../../AuditLog/components/AuditLog";
import { COMPETITION_LOG_TYPES } from "../../../AuditLog/utils/AuditLog";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { extractDay, formatTimeRange } from "../../../../lib/helper";
import QueryStatus from "../../../../components/QueryStatus";
import { useRefereesQuery } from "../../../../hooks/useQueries";
import { RefereeOptionType } from "../../../../lib/types";
import { useInvitationEmailMutation, useInvitationQuery } from "../../hooks/useInvitationQueries";
import EmailModal, { EmailState } from "../EmailModal";
import { InvitationOverviewType, InvitationPayload } from "../../utils/Invitation";
import { errorMessages } from "../../../../lib/errors";
import InvitationContent from "./InvitationContent";
import BookingList from "../../../Events/components/BookingList";
import InvitationReadOnly from "./InvitationReadOnly";

/**
 * Prepare, save and send the invitation of a competition, for its invitor.
 * Viewers of its categories only read it.
 */
function InvitationView({ pk }: { pk: number }) {
    const { t } = useTranslation(["invitations", "common", "grades"]);
    const query = useInvitationQuery(pk);
    useRecordTitle(query.data?.competition.event_name);
    const referees = useRefereesQuery();
    const [email, setEmail] = useState<EmailState | null>(null);
    const emailMutation = useInvitationEmailMutation(pk);

    function copyEmail(payload: InvitationPayload) {
        setEmail({ loading: true });
        emailMutation.mutate(payload, {
            onSuccess: (result) => setEmail({ email: result }),
            onError: (error) => setEmail({ errors: errorMessages(error, t("view.emailFailed")) }),
        });
    }

    const title = t("common:titles.invitation");
    return (
        <QueryStatus query={query} title={title} loadError={t("view.loadFailed")} forbidden={t("view.forbidden")}>
            {(data) =>
                "read_only" in data ? (
                    <InvitationReadOnly data={data} />
                ) : (
                    <QueryStatus query={referees} title={title} loadError={t("view.refereesFailed")}>
                        {(options) => (
                            <InvitationPage
                                data={data}
                                referees={options}
                                email={email}
                                onCopyEmail={copyEmail}
                                onShowEmail={setEmail}
                            />
                        )}
                    </QueryStatus>
                )
            }
        </QueryStatus>
    );
}

type PageProps = {
    data: InvitationOverviewType;
    referees: RefereeOptionType[];
    email: EmailState | null;
    onCopyEmail: (payload: InvitationPayload) => void;
    onShowEmail: (state: EmailState | null) => void;
};

function InvitationPage({ data, referees, email, onCopyEmail, onShowEmail }: PageProps) {
    const { t } = useTranslation(["invitations", "common", "grades"]);
    const { competition } = data;
    return (
        <div className="mb-5">
            <BackButton fallback={`/events/${competition.event}`} />
            <div className="d-flex flex-wrap justify-content-between align-items-start gap-2 mb-3">
                <div>
                    <h1 className="mb-1">{t("common:titles.invitation")}</h1>
                    <div className="text-body-secondary">
                        <strong className="text-body">{competition.event_name}</strong>
                        <span className="mx-2" aria-hidden="true">
                            ·
                        </span>
                        <i className="bi bi-calendar-event" aria-hidden="true" /> {extractDay(competition.start)},{" "}
                        {formatTimeRange(competition.start, competition.end)}
                        <span className="mx-2" aria-hidden="true">
                            ·
                        </span>
                        <i className="bi bi-geo-alt" aria-hidden="true" /> {competition.location}
                        {competition.desired_level && (
                            <>
                                <span className="mx-2" aria-hidden="true">
                                    ·
                                </span>
                                <i className="bi bi-award" aria-hidden="true" />{" "}
                                {t("view.desiredLicense", { license: competition.desired_level })}
                                {competition.minimum_level &&
                                    competition.minimum_level !== competition.desired_level && (
                                        <>
                                            {", "}
                                            {t("view.minimumLicense", { license: competition.minimum_level })}
                                        </>
                                    )}
                            </>
                        )}
                        {competition.info && (
                            <>
                                <span className="mx-2" aria-hidden="true">
                                    ·
                                </span>
                                {competition.info}
                            </>
                        )}
                    </div>
                </div>
            </div>
            {/* A new key starts the form from what was saved. */}
            <InvitationContent
                key={`${data.invitation.id}-${data.invitation.modified}-${data.last_sent?.sent}`}
                data={data}
                referees={referees}
                onCopyEmail={onCopyEmail}
                onShowEmail={onShowEmail}
            />
            {competition.has_accommodation && <BookingList event={competition.event} />}
            <AuditLog
                className="mt-4"
                target={`competition.competition:${competition.id}`}
                types={COMPETITION_LOG_TYPES}
            />
            <EmailModal state={email} onHide={() => onShowEmail(null)} />
        </div>
    );
}

export default InvitationView;
