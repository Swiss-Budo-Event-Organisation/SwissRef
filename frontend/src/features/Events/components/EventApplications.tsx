import { FormEvent, useState } from "react";
import { Alert, Badge, Button, Card, Dropdown, Form, InputGroup, Table } from "react-bootstrap";
import { useTranslation } from "react-i18next";
import { toast } from "react-toastify";
import { errorMessages } from "../../../lib/errors";
import { extractDay } from "../../../lib/helper";
import { CompetitionType, RefereeOptionType } from "../../../lib/types";
import LoadingIndicator from "../../../components/LoadingIndicator";
import { ConfirmModal } from "../../../components/ConfirmModal";
import { useConfirm } from "../../../hooks/useConfirm";
import {
    useAddApplicationMutation,
    useChangeApplicationMutation,
    useEventApplicationsQuery,
} from "../hooks/useEventFormQueries";
import { useRefereesQuery } from "../../../hooks/useQueries";
import { EventApplicationType } from "../utils/EventForm";
import { useCanPurgeApplications } from "../../../hooks/usePermissions";
import StatusBadge from "../../../components/StatusBadge";
import { CANCELLED, DECLINED } from "../utils/Application";

/** Statuses an admin sets to take an application out. */
const REMOVED = [CANCELLED, DECLINED];

type RemoveProps = { eventId: number; application: EventApplicationType };

/**
 * Admins may set an application to cancelled or declined; staff members
 * may also delete it from the database.
 */
function RemoveApplication({ eventId, application }: RemoveProps) {
    const { t } = useTranslation(["events", "common", "invitations"]);
    const canPurge = useCanPurgeApplications();
    const [deleting, setDeleting] = useState(false);
    const mutation = useChangeApplicationMutation(eventId, application.id, {
        onSuccess: (status) => {
            const done = status === null ? "deleted" : status === CANCELLED ? "cancelled" : "declined";
            toast.success(t(`applications.done.${done}`, { name: application.name }));
        },
        onError: (error) => errorMessages(error, t("applications.changeFailed")).forEach((m) => toast.error(m)),
    });

    const { confirm, dialog } = useConfirm();

    function remove() {
        setDeleting(true);
    }

    /** Cancelling or declining tells the referee, so ask first. */
    async function changeStatus(status: typeof CANCELLED | typeof DECLINED) {
        const cancel = status === CANCELLED;
        const confirmed = await confirm({
            title: cancel
                ? t("applications.cancelTitle", { name: application.name })
                : t("applications.declineTitle", { name: application.name }),
            body: cancel
                ? t("applications.cancelBody", { name: application.name })
                : t("applications.declineBody", { name: application.name }),
            confirmLabel: cancel ? t("applications.setCancelled") : t("applications.setDeclined"),
            variant: "warning",
        });
        if (confirmed) mutation.mutate(status);
    }

    return (
        <>
            <Dropdown align="end">
                <Dropdown.Toggle
                    variant="outline-danger"
                    size="sm"
                    disabled={mutation.isPending}
                    aria-label={t("applications.removeName", { name: application.name })}
                >
                    <i className="bi bi-person-dash" aria-hidden="true" /> {t("common:actions.remove")}
                </Dropdown.Toggle>
                <Dropdown.Menu className="shadow">
                    <Dropdown.Item
                        as="button"
                        disabled={application.status === CANCELLED}
                        onClick={() => changeStatus(CANCELLED)}
                    >
                        {t("applications.setCancelled")}
                    </Dropdown.Item>
                    <Dropdown.Item
                        as="button"
                        disabled={application.status === DECLINED}
                        onClick={() => changeStatus(DECLINED)}
                    >
                        {t("applications.setDeclined")}
                    </Dropdown.Item>
                    {canPurge && (
                        <>
                            <Dropdown.Divider />
                            <Dropdown.Item as="button" className="text-danger" onClick={remove}>
                                {t("applications.deleteFromDb")}
                            </Dropdown.Item>
                        </>
                    )}
                </Dropdown.Menu>
            </Dropdown>
            <ConfirmModal
                show={deleting}
                title={t("applications.deleteTitle")}
                body={t("applications.deleteBody", { name: application.name })}
                confirmLabel={t("common:actions.delete")}
                busy={mutation.isPending}
                onCancel={() => setDeleting(false)}
                onConfirm={() => mutation.mutate(null, { onSettled: () => setDeleting(false) })}
            />
            {dialog}
        </>
    );
}

type DayProps = {
    eventId: number;
    competition: CompetitionType;
    applications: EventApplicationType[];
    referees: RefereeOptionType[];
};

function CompetitionApplications({ eventId, competition, applications, referees }: DayProps) {
    const { t } = useTranslation(["events", "common", "invitations"]);
    const [referee, setReferee] = useState("");
    const applied = new Set(applications.map((a) => a.user));
    const available = referees.filter((r) => !applied.has(r.id));
    const title = `${extractDay(competition.start)}${competition.info ? ` – ${competition.info}` : ""}`;

    const mutation = useAddApplicationMutation(eventId, competition.id, {
        onSuccess: () => {
            const name = referees.find((r) => r.id === Number(referee))?.name ?? t("applications.theReferee");
            toast.success(t("applications.added", { name }));
            setReferee("");
        },
        onError: (error) =>
            errorMessages(error, t("applications.addFailed")).forEach((message) => toast.error(message)),
    });

    function handleSubmit(e: FormEvent) {
        e.preventDefault();
        if (referee) mutation.mutate(Number(referee));
    }

    const selectId = `add-application-${competition.id}`;
    return (
        <Card className="mb-3" as="section" aria-label={t("applications.label", { title })}>
            <Card.Header className="d-flex justify-content-between align-items-center">
                <strong>{title}</strong>
                <Badge bg="secondary" pill>
                    {applications.length}
                </Badge>
            </Card.Header>
            <Card.Body>
                {applications.length === 0 ? (
                    <p className="text-body-secondary">{t("applications.none")}</p>
                ) : (
                    <Table size="sm" className="mb-3 align-middle">
                        {/* No "responsive" wrapper: its scrolling would clip the Remove menu. */}
                        <thead>
                            <tr>
                                <th>{t("invitations:table.referee")}</th>
                                <th>{t("invitations:table.status")}</th>
                                <th className="d-none d-sm-table-cell">{t("invitations:table.applied")}</th>
                                <th>
                                    <span className="visually-hidden">{t("common:actions.actions")}</span>
                                </th>
                            </tr>
                        </thead>
                        <tbody>
                            {applications.map((a) => (
                                <tr
                                    key={a.id}
                                    className={REMOVED.includes(a.status) ? "text-body-secondary" : undefined}
                                >
                                    <td className="text-break">{a.name}</td>
                                    <td>
                                        <StatusBadge status={a.status} label={a.status_display} />
                                    </td>
                                    <td className="d-none d-sm-table-cell">{extractDay(a.created)}</td>
                                    <td className="text-end">
                                        <RemoveApplication eventId={eventId} application={a} />
                                    </td>
                                </tr>
                            ))}
                        </tbody>
                    </Table>
                )}
                {available.length === 0 ? (
                    <p className="text-body-secondary mb-0">{t("applications.allApplied")}</p>
                ) : (
                    <Form onSubmit={handleSubmit}>
                        <Form.Label htmlFor={selectId}>{t("applications.add")}</Form.Label>
                        <InputGroup>
                            <Form.Select
                                id={selectId}
                                value={referee}
                                onChange={(e) => setReferee(e.target.value)}
                                disabled={mutation.isPending}
                            >
                                <option value="">{t("invitations:add.choose")}</option>
                                {available.map((r) => (
                                    <option key={r.id} value={r.id}>
                                        {r.name}
                                    </option>
                                ))}
                            </Form.Select>
                            <Button type="submit" variant="outline-primary" disabled={!referee || mutation.isPending}>
                                <i className="bi bi-person-plus" aria-hidden="true" /> {t("invitations:add.add")}
                            </Button>
                        </InputGroup>
                        <Form.Text>{t("applications.addHelp")}</Form.Text>
                    </Form>
                )}
            </Card.Body>
        </Card>
    );
}

type Props = { eventId: number; competitions: CompetitionType[] };

/** Applications for every competition day of an event, for its admins. */
function EventApplications({ eventId, competitions }: Props) {
    const { t } = useTranslation(["events", "common", "invitations"]);
    const applications = useEventApplicationsQuery(eventId);
    const referees = useRefereesQuery();

    if (applications.isLoading || referees.isLoading) return <LoadingIndicator />;
    if (applications.isError || referees.isError) {
        return <Alert variant="danger">{t("applications.loadFailed")}</Alert>;
    }
    return (
        <>
            {competitions.map((competition) => (
                <CompetitionApplications
                    key={competition.id}
                    eventId={eventId}
                    competition={competition}
                    applications={(applications.data ?? []).filter((a) => a.competition === competition.id)}
                    referees={referees.data ?? []}
                />
            ))}
        </>
    );
}

export default EventApplications;
