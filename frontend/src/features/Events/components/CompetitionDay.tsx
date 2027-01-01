import { ReactNode } from "react";
import { Badge, Card, Col, Row, Table } from "react-bootstrap";
import { useTranslation } from "react-i18next";
import { Link } from "react-router-dom";
import i18n from "../../../i18n";
import { extractDay, formatDateTime, formatTimeRange, license } from "../../../lib/helper";
import { CompetitionType, LicenseType, RefereeOptionType } from "../../../lib/types";
import { registrationClosedReason } from "../utils/Competition";
import { CategoryType, durationMinutes, EventApplicationType } from "../utils/EventForm";
import StatusBadge from "../../../components/StatusBadge";
import { isActiveStatus } from "../utils/Application";

export function ApplicationStatus({ application }: { application: EventApplicationType }) {
    return <StatusBadge status={application.status} label={application.status_display} />;
}

/** The part of the name matching the search, highlighted. */
function Highlight({ text, search }: { text: string; search: string }) {
    const start = search ? text.toLowerCase().indexOf(search.toLowerCase()) : -1;
    if (start < 0) return <>{text}</>;
    const end = start + search.length;
    return (
        <>
            {text.slice(0, start)}
            <mark className="px-0">{text.slice(start, end)}</mark>
            {text.slice(end)}
        </>
    );
}

function hours(competition: CompetitionType): string {
    const end = new Date(new Date(competition.start).getTime() + durationMinutes(competition.duration) * 60_000);
    return formatTimeRange(competition.start, end);
}

function registration(competition: CompetitionType): string {
    if (!competition.application) return i18n.t("events:details.notPossible");
    const opens = competition.application_open
        ? formatDateTime(competition.application_open)
        : i18n.t("events:details.now");
    const closes = competition.application_close
        ? formatDateTime(competition.application_close)
        : i18n.t("events:details.theStart");
    return i18n.t("events:details.fromUntil", { opens, closes });
}

type Lookups = {
    categories: CategoryType[];
    licenses: LicenseType[];
    referees: RefereeOptionType[];
};

function Detail({ label, children }: { label: string; children: ReactNode }) {
    return (
        <>
            <dt className="col-5 text-body-secondary fw-normal">{label}</dt>
            <dd className="col-7 mb-2">{children}</dd>
        </>
    );
}

type DayProps = {
    competition: CompetitionType;
    applications: EventApplicationType[];
    total: number;
    search: string;
    lookups: Lookups;
};

function CompetitionDay({ competition, applications, total, search, lookups }: DayProps) {
    const { t } = useTranslation(["events", "common", "grades", "invitations"]);
    const referee = (id: number | null) =>
        id === null ? "–" : (lookups.referees.find((r) => r.id === id)?.name ?? "–");
    const categories = competition.category
        .map((id) => lookups.categories.find((c) => c.id === id)?.name)
        .filter(Boolean);
    const open = registrationClosedReason(competition) === null;
    const active = applications.filter((a) => isActiveStatus(a.status)).length;
    const title = extractDay(competition.start);

    return (
        <Card className="mb-4 shadow-sm" as="section" aria-label={t("details.label", { title })}>
            <Card.Header className="d-flex flex-wrap align-items-center gap-2">
                <h2 className="h6 mb-0">{title}</h2>
                <span className="text-body-secondary">{hours(competition)}</span>
                {competition.info && (
                    <span>
                        <span aria-hidden="true">·</span> {competition.info}
                    </span>
                )}
                <span className="ms-auto d-flex gap-1 flex-wrap align-items-center">
                    {categories.map((name) => (
                        <Badge key={name} bg="body-tertiary" className="border text-body fw-normal">
                            {name}
                        </Badge>
                    ))}
                    {(competition.can_invite || competition.can_view_invitation) && (
                        <Link
                            to={`/competitions/${competition.id}/invitation`}
                            className="btn btn-outline-primary ms-2"
                        >
                            <i className="bi bi-envelope" aria-hidden="true" /> {t("common:titles.invitation")}
                            <span className="visually-hidden"> {t("competition.forDay", { day: title })}</span>
                        </Link>
                    )}
                </span>
            </Card.Header>
            <Card.Body>
                <Row className="g-4">
                    <Col lg={4}>
                        <h3 className="h6 text-body-secondary">{t("details.details")}</h3>
                        <dl className="row mb-0 small">
                            <Detail label={t("day.invitor")}>{referee(competition.invitor)}</Detail>
                            <Detail label={t("day.desiredLevel")}>
                                {license(competition.desired_level, lookups.licenses)}
                            </Detail>
                            <Detail label={t("day.minimumLevel")}>
                                {competition.minimum_level === null
                                    ? t("day.noLicense")
                                    : license(competition.minimum_level, lookups.licenses)}
                            </Detail>
                            <Detail label={t("day.mats")}>{competition.competition_fields ?? "–"}</Detail>
                            <Detail label={t("day.referees")}>{competition.referees ?? "–"}</Detail>
                            <Detail label={t("day.observers")}>{competition.observers ?? "–"}</Detail>
                            <Detail label={t("details.registration")}>
                                {registration(competition)}{" "}
                                <Badge bg={open ? "success" : "secondary"}>
                                    <i className={`bi bi-${open ? "unlock" : "lock"}`} aria-hidden="true" />{" "}
                                    {open ? t("details.open") : t("details.closed")}
                                </Badge>
                            </Detail>
                        </dl>
                    </Col>
                    <Col lg={8}>
                        <div className="d-flex flex-wrap justify-content-between align-items-baseline column-gap-2 mb-2">
                            <h3 className="h6 text-body-secondary mb-0">{t("edit.applications")}</h3>
                            <span className="small">
                                {search
                                    ? t("details.match", { found: applications.length, count: total })
                                    : t("details.total", { count: total, active })}
                            </span>
                        </div>
                        {applications.length === 0 ? (
                            <p className="text-body-secondary mb-0">
                                {search ? t("details.noMatch", { term: search }) : t("applications.none")}
                            </p>
                        ) : (
                            <Table size="sm" hover className="mb-0 align-middle">
                                <thead>
                                    <tr>
                                        <th>{t("invitations:table.referee")}</th>
                                        <th>{t("invitations:table.status")}</th>
                                        <th className="text-end">{t("invitations:table.applied")}</th>
                                    </tr>
                                </thead>
                                <tbody>
                                    {applications.map((a) => (
                                        <tr key={a.id}>
                                            <td>
                                                <Highlight text={a.name} search={search} />
                                            </td>
                                            <td>
                                                <ApplicationStatus application={a} />
                                            </td>
                                            <td className="text-end text-body-secondary">{extractDay(a.created)}</td>
                                        </tr>
                                    ))}
                                </tbody>
                            </Table>
                        )}
                    </Col>
                </Row>
            </Card.Body>
        </Card>
    );
}

export default CompetitionDay;
