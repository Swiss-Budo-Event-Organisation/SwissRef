import { FormEvent, useState } from "react";
import { Alert, Button, ButtonGroup, Card, Col, Dropdown, Form, Row } from "react-bootstrap";
import { useTranslation } from "react-i18next";
import { toast } from "react-toastify";
import { formatDateTime } from "../../../../lib/helper";
import RefereePicker from "../../../../components/RefereePicker";
import { useDirtyState } from "../../../../hooks/useDirtyState";
import { useConfirm } from "../../../../hooks/useConfirm";
import FormField from "../../../../components/FormField";
import { CANCELLED } from "../../../Events/utils/Application";
import { RefereeOptionType } from "../../../../lib/types";
import { useMarkSentMutation, useSaveInvitationMutation } from "../../hooks/useInvitationQueries";
import { useUnsavedChangesGuard } from "../../../../hooks/useUnsavedChangesGuard";
import { EmailState } from "../EmailModal";
import {
    headReferee,
    InvitationForm,
    invitationForm,
    InvitationOverviewType,
    InvitationPayload,
    getInvitationConflicts,
    InvitationConflictType,
    invitationConflicts,
    invitationPayload,
    isInvited,
    payloadSnapshot,
    MAX_TRAVEL_GROUPS,
    setTravelGroups,
    toggleReferee,
} from "../../utils/Invitation";
import { errorMessages } from "../../../../lib/errors";
import ConflictList from "./ConflictList";
import FurtherRecipients from "./FurtherRecipients";
import InvitationPreview from "./InvitationPreview";
import RefereeTable, { Row as TableRow } from "./RefereeTable";

/** What goes ahead once the conflicts are acknowledged. */
type ConflictAction = "save" | "send" | "mark";

type ContentProps = {
    data: InvitationOverviewType;
    referees: RefereeOptionType[];
    /** Show the e-mail of the form, to send it yourself. */
    onCopyEmail: (payload: InvitationPayload) => void;
    /** Show the e-mail returned after marking the invitation as sent. */
    onShowEmail: (state: EmailState) => void;
};

function InvitationContent({ data, referees, onCopyEmail, onShowEmail }: ContentProps) {
    const { t } = useTranslation(["invitations", "common", "grades"]);
    const [form, setForm] = useState<InvitationForm>(() => invitationForm(data));
    const [errors, setErrors] = useState<string[]>([]);
    const { confirm, dialog } = useConfirm();
    // What was loaded or last saved, to ask before leaving with changes.
    const { dirty, markSaved } = useDirtyState(invitationPayload(form), payloadSnapshot);
    useUnsavedChangesGuard(dirty, confirm);
    const competition = data.competition;
    const applied = new Set(data.applications.map((a) => a.user));
    const observers = new Set(data.observers);
    const names = new Map(referees.map((r) => [r.id, r.name]));
    data.applications.forEach((a) => names.set(a.user, a.name));

    // Referees selected without an application come after the applications.
    const [added, setAdded] = useState<number[]>(() =>
        form.referees.map((r) => r.referee).filter((r) => !applied.has(r)),
    );
    const licenses = data.licenses ?? {};
    const places = data.places ?? {};
    const rows: TableRow[] = [
        ...data.applications.map((a) => ({
            referee: a.user,
            name: a.name,
            license: licenses[a.user],
            place: places[a.user],
            application: a,
        })),
        ...added
            .filter((r) => !applied.has(r))
            .map((r) => ({
                referee: r,
                name: names.get(r) ?? t("unknownReferee"),
                license: licenses[r],
                place: places[r],
            })),
    ];
    const listed = new Set(rows.map((r) => r.referee));
    // The license is part of the label, so that the search finds referees by it too.
    const options = referees
        .filter((r) => !listed.has(r.id))
        .map((r) => (licenses[r.id] ? { ...r, name: `${r.name} (${licenses[r.id].name})` } : r));

    const [checking, setChecking] = useState(false);

    /** Whether to go ahead although invited referees have an overlapping appointment. */
    function confirmConflicts(conflicts: InvitationConflictType[], action: ConflictAction): Promise<boolean> {
        return confirm({
            title: t("conflicts.title"),
            body: <ConflictList conflicts={conflicts} />,
            confirmLabel: t(`conflicts.${action}`),
            cancelLabel: t("conflicts.back"),
            variant: "primary",
        });
    }

    /**
     * Whether to go ahead although invited referees have an overlapping
     * appointment, as the server answered. Null if it refused for another
     * reason.
     */
    async function acknowledgeConflicts(error: unknown, action: ConflictAction): Promise<boolean | null> {
        const conflicts = invitationConflicts(error);
        if (!conflicts) return null;
        setErrors([]);
        return confirmConflicts(conflicts, action);
    }

    /**
     * Before asking to send, show the conflicts: the payload to go ahead
     * with, acknowledging them, or null to go back. If the check fails, the
     * server checks again on sending.
     */
    async function conflictsFirst(payload: InvitationPayload, action: ConflictAction) {
        setChecking(true);
        let conflicts: InvitationConflictType[] = [];
        try {
            conflicts = await getInvitationConflicts(competition.id, payload);
        } catch {
            // The server checks again on sending.
        } finally {
            setChecking(false);
        }
        if (conflicts.length === 0) return payload;
        setErrors([]);
        return (await confirmConflicts(conflicts, action)) ? { ...payload, acknowledge_conflicts: true } : null;
    }

    const mutation = useSaveInvitationMutation(competition.id, competition.event, {
        onSuccess: (result, { send, payload }) => {
            setErrors([]);
            markSaved(payload);
            // The new data gives the form a new key, so it starts from what was saved.
            toast.success(send ? t("view.sent") : t("view.saved"));
            if (result.missing_email?.length) {
                toast.warning(t("view.missingEmail", { names: result.missing_email.join(", ") }));
            }
        },
        onError: async (error, { send, payload }) => {
            const acknowledged = await acknowledgeConflicts(error, send ? "send" : "save");
            if (acknowledged === null) setErrors(errorMessages(error, t("view.saveFailed")));
            else if (acknowledged) mutation.mutate({ send, payload: { ...payload, acknowledge_conflicts: true } });
        },
    });
    const markSent = useMarkSentMutation(competition.id, competition.event, {
        onSuccess: (result) => {
            setErrors([]);
            toast.success(t("view.markedSent"));
            if (result.email) onShowEmail({ email: result.email });
        },
        onError: async (error, payload) => {
            const acknowledged = await acknowledgeConflicts(error, "mark");
            if (acknowledged === null) setErrors(errorMessages(error, t("view.markFailed")));
            else if (acknowledged) markSentWithSaved({ ...payload, acknowledge_conflicts: true });
        },
    });

    function save(e: FormEvent) {
        e.preventDefault();
        mutation.mutate({ send: false, payload: invitationPayload(form) });
    }

    async function send() {
        const payload = await conflictsFirst(invitationPayload(form), "send");
        if (!payload) return;
        const count = invitationPayload(form).referees.length;
        const copies = form.copyUsers.length + form.copyEmails.length;
        const to = copies
            ? t("view.sendToWithCopies", { referees: t("view.referees", { count }), count: copies })
            : t("view.sendTo", { referees: t("view.referees", { count }) });
        const confirmed = await confirm({
            title: data.last_sent ? t("view.sendUpdateTitle") : t("view.sendTitle"),
            body: `${to} ${t("view.noCallBack")}`,
            confirmLabel: data.last_sent ? t("view.sendUpdate") : t("view.send"),
            variant: "primary",
        });
        if (confirmed) mutation.mutate({ send: true, payload });
    }

    async function markAsSent() {
        const payload = await conflictsFirst(invitationPayload(form), "mark");
        if (!payload) return;
        const confirmed = await confirm({
            title: t("view.markTitle"),
            body: t("view.markBody"),
            confirmLabel: t("view.mark"),
            variant: "primary",
        });
        if (!confirmed) return;
        markSentWithSaved(payload);
    }

    function markSentWithSaved(payload: InvitationPayload) {
        markSent.mutate(payload, { onSuccess: () => markSaved(payload) });
    }

    const selected = invitationPayload(form).referees.length;
    const needed = competition.referees;
    const disabled = mutation.isPending || markSent.isPending || checking;
    const missing = [
        selected === 0 && t("view.missing.referee"),
        headReferee(form) === null && t("view.missing.head"),
        form.subject.trim() === "" && t("view.missing.subject"),
    ].filter(Boolean) as string[];
    const canSend = missing.length === 0;

    return (
        <Form onSubmit={save}>
            {data.last_sent && (
                <Alert variant="info">
                    {data.last_sent.emailed === false
                        ? t("view.lastMarked", { date: formatDateTime(data.last_sent.sent as string) })
                        : t("view.lastSent", { date: formatDateTime(data.last_sent.sent as string) })}{" "}
                    {data.invitation.id === null ? t("view.goesAsUpdate") : t("view.notSentYet")}
                </Alert>
            )}
            {!data.last_sent && data.invitation.id !== null && data.invitation.modified && (
                <Alert variant="secondary">{t("view.draft", { date: formatDateTime(data.invitation.modified) })}</Alert>
            )}
            {errors.length > 0 && (
                <Alert variant="danger">
                    {errors.map((m) => (
                        <div key={m}>{m}</div>
                    ))}
                </Alert>
            )}
            <Row className="g-4">
                <Col xs={12}>
                    <Card className="shadow-sm">
                        <Card.Header className="d-flex justify-content-between align-items-center">
                            <h2 className="h6 mb-0 fw-bold">{t("groups.referee")}</h2>
                            <span className="small">
                                {needed ? t("view.selectedOf", { selected, needed }) : t("view.selected", { selected })}
                            </span>
                        </Card.Header>
                        <Card.Body>
                            <Form.Group className="d-flex align-items-center gap-2 mb-3" controlId="travel-groups">
                                <Form.Label className="mb-0">{t("travel.count")}</Form.Label>
                                <Form.Control
                                    type="number"
                                    size="sm"
                                    className="w-auto"
                                    min={0}
                                    max={MAX_TRAVEL_GROUPS}
                                    value={form.travelGroups}
                                    disabled={disabled}
                                    onChange={(e) => setForm(setTravelGroups(form, Number(e.target.value)))}
                                />
                                <Form.Text>{t("travel.help")}</Form.Text>
                            </Form.Group>
                            <RefereeTable
                                rows={rows}
                                roles={data.roles}
                                observers={observers}
                                form={form}
                                setForm={setForm}
                                disabled={disabled}
                                onRemove={(r) => {
                                    setAdded(added.filter((a) => a !== r));
                                    if (isInvited(form, r)) setForm(toggleReferee(form, r));
                                }}
                            />
                            <RefereePicker
                                id="add-referee"
                                label={t("add.label")}
                                placeholder={t("add.choose")}
                                addLabel={
                                    <>
                                        <i className="bi bi-person-plus" aria-hidden="true" /> {t("add.add")}
                                    </>
                                }
                                options={options}
                                disabled={disabled}
                                onAdd={({ id }) => {
                                    setAdded([...added, id]);
                                    if (!isInvited(form, id)) setForm(toggleReferee(form, id));
                                }}
                            />
                            <Form.Text className="d-block mb-1">{t("view.rolesHelp")}</Form.Text>
                            <Form.Text>{t("view.statusHelp")}</Form.Text>
                            {data.applications.some((a) => a.status === CANCELLED && a.selectable) && (
                                <Form.Text className="d-block mt-1">
                                    <i className="bi bi-shield-lock" aria-hidden="true" /> {t("view.staffHelp")}
                                </Form.Text>
                            )}
                        </Card.Body>
                    </Card>
                </Col>
                <Col xs={12}>
                    <Card className="shadow-sm">
                        <Card.Header>
                            <h2 className="h6 mb-0 fw-bold">{t("view.email")}</h2>
                        </Card.Header>
                        <Card.Body>
                            <Row className="g-4">
                                <Col lg={6}>
                                    <FormField id="invitation-subject" label={t("email.subject")} required>
                                        <Form.Control
                                            value={form.subject}
                                            maxLength={240}
                                            required
                                            disabled={disabled}
                                            onChange={(e) => setForm({ ...form, subject: e.target.value })}
                                        />
                                    </FormField>
                                    <Form.Group className="mb-3" controlId="invitation-message">
                                        <Form.Label>{t("view.message")}</Form.Label>
                                        <Form.Control
                                            as="textarea"
                                            rows={7}
                                            value={form.message}
                                            disabled={disabled}
                                            placeholder={t("view.messagePlaceholder")}
                                            aria-describedby="invitation-greeting-note"
                                            onChange={(e) => setForm({ ...form, message: e.target.value })}
                                        />
                                        <Form.Text id="invitation-greeting-note" className="d-block">
                                            <i className="bi bi-info-circle" aria-hidden="true" />{" "}
                                            {t("view.greetingHelp")}
                                        </Form.Text>
                                        <Form.Text>{t("view.contentHelp")}</Form.Text>
                                    </Form.Group>
                                </Col>
                                <Col lg={6}>
                                    <FurtherRecipients
                                        users={form.copyUsers}
                                        emails={form.copyEmails}
                                        onChange={({ users, emails }) =>
                                            setForm({ ...form, copyUsers: users, copyEmails: emails })
                                        }
                                        referees={referees}
                                        disabled={disabled}
                                    />
                                    <InvitationPreview form={form} names={names} />
                                </Col>
                            </Row>
                        </Card.Body>
                        <Card.Footer className="d-flex flex-wrap justify-content-end align-items-center gap-2">
                            {!canSend && (
                                <span id="invitation-send-missing" className="small text-body-secondary me-auto">
                                    {t("view.toSend", { missing: missing.join(", ") })}
                                </span>
                            )}
                            <Button type="submit" variant="outline-primary" disabled={disabled}>
                                <i className="bi bi-save" aria-hidden="true" /> {t("common:actions.save")}
                            </Button>
                            <Button
                                variant="primary"
                                onClick={send}
                                disabled={disabled || !canSend}
                                aria-describedby={canSend ? undefined : "invitation-send-missing"}
                            >
                                <i className="bi bi-send" aria-hidden="true" />{" "}
                                {data.last_sent ? t("view.sendUpdate") : t("view.send")}
                            </Button>
                            <Dropdown as={ButtonGroup} align="end">
                                <Dropdown.Toggle
                                    variant="outline-secondary"
                                    aria-label={t("view.more")}
                                    title={t("view.more")}
                                    disabled={disabled}
                                >
                                    <i className="bi bi-three-dots" aria-hidden="true" />
                                </Dropdown.Toggle>
                                <Dropdown.Menu>
                                    <Dropdown.Item
                                        as="button"
                                        type="button"
                                        onClick={() => onCopyEmail(invitationPayload(form))}
                                    >
                                        <i className="bi bi-clipboard" aria-hidden="true" /> {t("view.copyEmail")}
                                    </Dropdown.Item>
                                    <Dropdown.Item as="button" type="button" onClick={markAsSent} disabled={!canSend}>
                                        <i className="bi bi-check2-square" aria-hidden="true" /> {t("view.markMenu")}
                                    </Dropdown.Item>
                                </Dropdown.Menu>
                            </Dropdown>
                        </Card.Footer>
                    </Card>
                </Col>
            </Row>
            {dialog}
        </Form>
    );
}

export default InvitationContent;
