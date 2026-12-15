import { ReactNode } from "react";
import { Badge, Card, Col, ListGroup, Row } from "react-bootstrap";
import { useTranslation } from "react-i18next";
import { Link } from "react-router-dom";
import { formatDate } from "../../../lib/helper";
import {
    countActions,
    DashboardCompetitionType,
    DashboardType,
    formatBirthday,
    MissingRefereesType,
} from "../utils/Dashboard";

type SectionProps = {
    id: string;
    icon: string;
    title: string;
    /** Shown in the header beside the title, such as a count. */
    badge?: ReactNode;
    /** The items as ListGroup items; the empty text is shown when there are none. */
    children?: ReactNode;
    empty: ReactNode;
    /** A link below the items, such as to the full list. */
    footer?: ReactNode;
};

/** A card of the dashboard: a titled list, or a note when the list is empty. */
function Section({ id, icon, title, badge, children, empty, footer }: SectionProps) {
    const headingId = `dashboard-${id}`;
    return (
        <Card as="section" className="h-100" aria-labelledby={headingId}>
            <Card.Header className="d-flex align-items-center gap-2">
                <i className={`bi ${icon}`} aria-hidden="true" />
                <Card.Title as="h2" className="h6 mb-0 me-auto" id={headingId}>
                    {title}
                </Card.Title>
                {badge}
            </Card.Header>
            {children ? (
                <ListGroup variant="flush">{children}</ListGroup>
            ) : (
                <Card.Body className="text-body-secondary">{empty}</Card.Body>
            )}
            {footer && <Card.Footer className="bg-transparent">{footer}</Card.Footer>}
        </Card>
    );
}

/** A competition as a list item: the event as a link, its day and its location. */
function CompetitionItem({
    item,
    to,
    children,
}: {
    item: DashboardCompetitionType;
    to?: string;
    children?: ReactNode;
}) {
    return (
        <ListGroup.Item className="d-flex flex-wrap align-items-center column-gap-3 row-gap-1">
            <div className="me-auto">
                <Link to={to ?? `/events/${item.event}`} className="fw-semibold">
                    {item.name}
                </Link>
                <div className="small text-body-secondary">
                    <i className="bi bi-calendar-event" aria-hidden="true" /> {formatDate(item.start)}
                    <span className="mx-2" aria-hidden="true">
                        ·
                    </span>
                    <i className="bi bi-geo-alt" aria-hidden="true" /> {item.location}
                </div>
            </div>
            {children}
        </ListGroup.Item>
    );
}

/** A neutral chip with a count, as the design guideline describes. */
function CountChip({ count, label }: { count: number; label: string }) {
    return (
        <Badge pill bg="body-tertiary" className="border text-body fw-normal">
            {count}
            <span className="visually-hidden"> {label}</span>
        </Badge>
    );
}

function Actions({ actions }: { actions: DashboardType["actions"] }) {
    const { t } = useTranslation("dashboard");
    const count = countActions(actions);
    const items = [
        ...actions.open_attendance.map((item) => (
            <CompetitionItem
                key={`attendance-${item.competition}`}
                item={item}
                to={`/competitions/${item.competition}/attendance`}
            >
                <span className="small">
                    <i className="bi bi-clipboard-check me-1" aria-hidden="true" />
                    {t("actions.attendance")}
                </span>
            </CompetitionItem>
        )),
        ...actions.invitations_to_send.map((item) => (
            <CompetitionItem
                key={`invitation-${item.competition}`}
                item={item}
                to={`/competitions/${item.competition}/invitation`}
            >
                <span className="small">
                    <i className="bi bi-envelope me-1" aria-hidden="true" />
                    {t("actions.invitation")}
                </span>
            </CompetitionItem>
        )),
        ...actions.expenses_to_confirm.map((item) => (
            <ListGroup.Item key={`expenses-${item.event}`} action as={Link} to={`/events/${item.event}/expenses`}>
                <i className="bi bi-cash-coin me-2" aria-hidden="true" />
                {t("actions.expenses", { name: item.name })}
            </ListGroup.Item>
        )),
        ...actions.expenses_to_review.map((item) => (
            <ListGroup.Item key={`expenses-review-${item.event}`} action as={Link} to={`/events/${item.event}/details`}>
                <i className="bi bi-cash-coin me-2" aria-hidden="true" />
                {t("actions.expensesReview", { name: item.name, count: item.changed })}
            </ListGroup.Item>
        )),
    ];
    if (actions.pending_accounts) {
        items.push(
            <ListGroup.Item key="pending" action as={Link} to="/users/pending">
                <i className="bi bi-person-check me-2" aria-hidden="true" />
                {t("actions.pendingAccounts", { count: actions.pending_accounts })}
            </ListGroup.Item>,
        );
    }
    return (
        <Section
            id="actions"
            icon="bi-list-check"
            title={t("actions.title")}
            badge={count > 0 && <CountChip count={count} label={t("actions.waiting")} />}
            empty={t("actions.none")}
        >
            {items.length > 0 && items}
        </Section>
    );
}

function Invitations({ invitations }: { invitations: DashboardType["invitations"] }) {
    const { t } = useTranslation("dashboard");
    return (
        <Section
            id="invitations"
            icon="bi-envelope-check"
            title={t("invitations.title")}
            empty={t("invitations.none")}
            footer={<Link to="/applications">{t("invitations.all")}</Link>}
        >
            {invitations.length > 0 &&
                invitations.map((item) => <CompetitionItem key={item.application} item={item} />)}
        </Section>
    );
}

function LastParticipation({ participation }: { participation: DashboardType["last_participation"] }) {
    const { t } = useTranslation("dashboard");
    return (
        <Section
            id="participation"
            icon="bi-clock-history"
            title={t("participation.title")}
            empty={t("participation.none")}
            footer={<Link to="/history">{t("participation.grades")}</Link>}
        >
            {participation && <CompetitionItem item={participation} />}
        </Section>
    );
}

function Birthdays({ birthdays, days }: { birthdays: DashboardType["birthdays"]; days: number }) {
    const { t } = useTranslation("dashboard");
    return (
        <Section
            id="birthdays"
            icon="bi-cake2"
            title={t("birthdays.title")}
            empty={t("birthdays.none", { count: days })}
        >
            {birthdays.length > 0 &&
                birthdays.map((birthday) => (
                    <ListGroup.Item key={birthday.user} className="d-flex flex-wrap justify-content-between gap-2">
                        <span>{birthday.name}</span>
                        <span className="text-body-secondary">{formatBirthday(birthday.date)}</span>
                    </ListGroup.Item>
                ))}
        </Section>
    );
}

function MissingReferees({ competitions }: { competitions: MissingRefereesType[] }) {
    const { t } = useTranslation("dashboard");
    return (
        <Section
            id="missing"
            icon="bi-people"
            title={t("missing.title")}
            empty={t("missing.none")}
            footer={<Link to="/events">{t("missing.all")}</Link>}
        >
            {competitions.length > 0 &&
                competitions.map((item) => (
                    <CompetitionItem key={item.competition} item={item}>
                        <div className="d-flex flex-column align-items-end gap-1 small">
                            <span>{t("missing.count", { count: item.candidates, referees: item.referees })}</span>
                            {item.applied ? (
                                <span className="text-body-secondary">
                                    <i className="bi bi-check2 me-1" aria-hidden="true" />
                                    {t("missing.applied")}
                                </span>
                            ) : (
                                !item.registration_open && (
                                    <span className="text-body-secondary">{t("missing.closed")}</span>
                                )
                            )}
                        </div>
                    </CompetitionItem>
                ))}
        </Section>
    );
}

/** How many days ahead the server shows birthdays (competition.dashboard.BIRTHDAY_DAYS). */
export const BIRTHDAY_DAYS = 14;

/** The overview after login: what is due, the user's invitations and participation, birthdays and open places. */
function Dashboard({ data }: { data: DashboardType }) {
    return (
        <Row xs={1} lg={2} className="g-4">
            <Col>
                <Actions actions={data.actions} />
            </Col>
            <Col>
                <Invitations invitations={data.invitations} />
            </Col>
            <Col>
                <MissingReferees competitions={data.missing_referees} />
            </Col>
            <Col>
                <Row xs={1} className="g-4">
                    <Col>
                        <LastParticipation participation={data.last_participation} />
                    </Col>
                    <Col>
                        <Birthdays birthdays={data.birthdays} days={BIRTHDAY_DAYS} />
                    </Col>
                </Row>
            </Col>
        </Row>
    );
}

export default Dashboard;
