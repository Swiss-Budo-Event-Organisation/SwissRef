import { Card, Col, ListGroup, ListGroupItem } from "react-bootstrap";
import { Link } from "react-router-dom";
import { useTranslation } from "react-i18next";
import { toast } from "react-toastify";
import { useState } from "react";
import { type CompetitionType, type EventType } from "../../../lib/types";
import { extractDay, license } from "../../../lib/helper";
import LoadingIndicator from "../../../components/LoadingIndicator";
import SubmitButton from "../../../components/SubmitButton";
import { useLicenseQuery } from "../../../hooks/useQueries";
import { useApplyMutation } from "../hooks/useEventsQueries";
import { isActiveStatus } from "../utils/Application";
import { applyBlockedReason, applyErrorMessages } from "../utils/Competition";
import { invitedTo, requestServerErrors, RequestServerErrors } from "../utils/Accommodation";
import AccommodationRequestModal from "./AccommodationRequestModal";
import ListGroupItemIfLargerNumber from "./ListGroupItemIfLargerNumber";
import StatusBadge from "../../../components/StatusBadge";
import WithdrawButton from "./WithdrawButton";

function LicenseItem({ competition }: { competition: CompetitionType }) {
    const { t } = useTranslation(["events", "common", "grades"]);
    const licenseQuery = useLicenseQuery();
    if (licenseQuery.isLoading) {
        return (
            <ListGroupItem>
                <LoadingIndicator size="md" center={false} />
            </ListGroupItem>
        );
    }
    if (licenseQuery.isError) {
        return <ListGroupItem className="text-body-secondary">{t("competition.licenseFailed")}</ListGroupItem>;
    }
    return (
        <ListGroupItem>
            {t("competition.license", { license: license(competition.desired_level, licenseQuery.data) })}
            {competition.minimum_level === null
                ? ` ${t("competition.noLicense")}`
                : competition.desired_level != competition.minimum_level &&
                  ` ${t("competition.minimum", { license: license(competition.minimum_level, licenseQuery.data) })}`}
        </ListGroupItem>
    );
}

type Props = {
    competition: CompetitionType;
    /** The event, for its accommodation; without it applying asks for none. */
    event?: EventType;
};

function CompetitionDetail({ competition, event }: Props) {
    const { t } = useTranslation(["events", "common", "grades"]);
    const blockedReason = applyBlockedReason(competition);
    const day = extractDay(competition.start);
    const own = competition.own_application;
    const [asking, setAsking] = useState(false);
    const [requestErrors, setRequestErrors] = useState<RequestServerErrors>({ fields: {}, general: [] });
    // The first application for an event with offers asks for the accommodation.
    // Once invited, the referee no longer asks for any.
    const needsRequest =
        !!event && (event.accommodations?.length ?? 0) > 0 && !event.own_accommodation_request && !invitedTo(event);

    const apply = useApplyMutation(competition.id, competition.event, {
        onSuccess: () => {
            setAsking(false);
            toast.success(t("competition.applied"));
        },
        onError: (error) => {
            if (asking) setRequestErrors(requestServerErrors(error, applyErrorMessages(error)));
            else applyErrorMessages(error).forEach((message) => toast.error(message));
        },
    });

    function startApplying() {
        if (needsRequest) {
            setRequestErrors({ fields: {}, general: [] });
            setAsking(true);
        } else {
            apply.mutate(undefined);
        }
    }

    return (
        <>
            <Col>
                <Card>
                    <Card.Header as="h2" className="h6 mb-0 py-2">
                        {day}
                    </Card.Header>
                    <Card.Body>
                        {competition.info && <Card.Text>{competition.info}</Card.Text>}
                        <ListGroup variant="flush">
                            <ListGroupItemIfLargerNumber variable={competition.competition_fields}>
                                {t("competition.mats", { count: competition.competition_fields ?? 0 })}
                            </ListGroupItemIfLargerNumber>
                            <ListGroupItemIfLargerNumber variable={competition.referees}>
                                {t("competition.referees", { count: competition.referees ?? 0 })}
                            </ListGroupItemIfLargerNumber>
                            <ListGroupItemIfLargerNumber variable={competition.observers}>
                                {t("competition.observers", { count: competition.observers ?? 0 })}
                            </ListGroupItemIfLargerNumber>
                            <LicenseItem competition={competition} />
                        </ListGroup>
                        <div className="d-flex flex-wrap align-items-center gap-2 mt-3">
                            {own && isActiveStatus(own.status) ? (
                                <>
                                    <StatusBadge status={own.status} className="fs-6 me-auto" />
                                    {own.can_cancel && <WithdrawButton application={own.id} day={day} />}
                                </>
                            ) : (
                                <>
                                    {own && <StatusBadge status={own.status} className="fs-6" />}
                                    {/* Not disabled with the attribute only: the reason stays readable and linked. */}
                                    <SubmitButton
                                        type="button"
                                        busy={apply.isPending}
                                        disabled={blockedReason !== null}
                                        aria-describedby={blockedReason ? `apply-blocked-${competition.id}` : undefined}
                                        busyLabel={
                                            <>
                                                {t("competition.applying")}
                                                <span className="visually-hidden">
                                                    {" "}
                                                    {t("competition.forDay", { day })}
                                                </span>
                                            </>
                                        }
                                        onClick={startApplying}
                                    >
                                        {t("competition.apply")}
                                        <span className="visually-hidden"> {t("competition.forDay", { day })}</span>
                                    </SubmitButton>
                                    {blockedReason && (
                                        <p
                                            id={`apply-blocked-${competition.id}`}
                                            className="text-body-secondary mb-0 me-auto"
                                        >
                                            {blockedReason}
                                        </p>
                                    )}
                                </>
                            )}
                            {(competition.can_invite || competition.can_view_invitation) && (
                                <Link
                                    to={`/competitions/${competition.id}/invitation`}
                                    className="btn btn-outline-primary"
                                >
                                    <i className="bi bi-envelope" aria-hidden="true" /> {t("common:titles.invitation")}
                                    <span className="visually-hidden"> {t("competition.forDay", { day })}</span>
                                </Link>
                            )}
                            {(competition.can_confirm_attendance ||
                                competition.can_enter_grades ||
                                competition.can_view_attendance) && (
                                <Link
                                    to={
                                        competition.can_enter_grades && !competition.can_confirm_attendance
                                            ? `/competitions/${competition.id}/attendance/grades`
                                            : `/competitions/${competition.id}/attendance`
                                    }
                                    className="btn btn-outline-primary"
                                >
                                    <i className="bi bi-clipboard-check" aria-hidden="true" /> {t("grades:page.title")}
                                    <span className="visually-hidden"> {t("competition.forDay", { day })}</span>
                                </Link>
                            )}
                            {competition.can_give_feedback && (
                                <Link
                                    to={`/competitions/${competition.id}/feedback`}
                                    className="btn btn-outline-primary"
                                >
                                    <i className="bi bi-chat-square-text" aria-hidden="true" />{" "}
                                    {t("common:titles.contestFeedback")}
                                    <span className="visually-hidden"> {t("competition.forDay", { day })}</span>
                                </Link>
                            )}
                        </div>
                    </Card.Body>
                </Card>
                {event && asking && (
                    <AccommodationRequestModal
                        show
                        event={event}
                        submitLabel={t("competition.apply")}
                        busy={apply.isPending}
                        serverErrors={requestErrors}
                        onSubmit={(input) => apply.mutate(input)}
                        onHide={() => setAsking(false)}
                    />
                )}
            </Col>
        </>
    );
}

export default CompetitionDetail;
