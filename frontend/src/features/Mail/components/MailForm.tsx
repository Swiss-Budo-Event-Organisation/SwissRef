import { FormEvent, useId, useState } from "react";
import { Alert, Button, Form } from "react-bootstrap";
import { useTranslation } from "react-i18next";
import { toast } from "react-toastify";
import FormField from "../../../components/FormField";
import LoadingIndicator from "../../../components/LoadingIndicator";
import SubmitButton from "../../../components/SubmitButton";
import { useLicenseQuery } from "../../../hooks/useQueries";
import { errorMessages } from "../../../lib/errors";
import FurtherRecipients from "../../Invitations/components/InvitationView/FurtherRecipients";
import { useMailOptionsQuery, useMailUsersQuery, useSendMail } from "../hooks/useMailQueries";
import { addUsers, getMailUsers, MAX_RECIPIENTS } from "../utils/Mail";

/**
 * The e-mail to users and further addresses, for staff members and the
 * admins and observers of a category. Users are picked one by one or added
 * by user group and current license, and can be removed again. Nothing is
 * saved: the server hands the e-mail to the background job, which sends each
 * recipient their own.
 */
function MailForm() {
    const { t } = useTranslation(["mail", "common"]);
    const id = useId();
    const options = useMailOptionsQuery();
    const users = useMailUsersQuery(options.data?.can_send === true);
    const licenses = useLicenseQuery();
    const send = useSendMail();
    const [recipients, setRecipients] = useState<{ users: number[]; emails: string[] }>({ users: [], emails: [] });
    const [group, setGroup] = useState("");
    const [license, setLicense] = useState("");
    const [added, setAdded] = useState<string | null>(null);
    const [adding, setAdding] = useState(false);
    const [subject, setSubject] = useState("");
    const [body, setBody] = useState("");
    const [errors, setErrors] = useState<string[]>([]);
    const [subjectErrors, setSubjectErrors] = useState<string[]>([]);
    const [bodyErrors, setBodyErrors] = useState<string[]>([]);

    if (options.isLoading || (options.data?.can_send && users.isLoading)) return <LoadingIndicator />;
    if (options.isError || users.isError) return <Alert variant="danger">{t("loadFailed")}</Alert>;
    if (!options.data?.can_send) return <Alert variant="warning">{t("notAllowed")}</Alert>;

    const everyone = users.data ?? [];
    const total = recipients.users.length + recipients.emails.length;

    /** Adds the members of the chosen group (all users if none) whose current license is the chosen one (any if none). */
    async function addMany() {
        setAdding(true);
        setAdded(null);
        try {
            const found = await getMailUsers({
                groups: group ? [Number(group)] : [],
                licenses: license ? [Number(license)] : [],
            });
            const next = addUsers(
                recipients.users,
                found.map((u) => u.id),
            );
            setRecipients({ ...recipients, users: next });
            setAdded(t("added", { count: next.length - recipients.users.length }));
            setErrors([]);
        } catch (error) {
            setErrors(errorMessages(error, t("addFailed")));
        } finally {
            setAdding(false);
        }
    }

    async function submit(e: FormEvent) {
        e.preventDefault();
        const missingSubject = subject.trim() === "" ? [t("subjectRequired")] : [];
        const missingBody = body.trim() === "" ? [t("bodyRequired")] : [];
        setSubjectErrors(missingSubject);
        setBodyErrors(missingBody);
        if (total === 0) setErrors([t("noRecipient")]);
        else if (total > MAX_RECIPIENTS) setErrors([t("tooMany", { count: MAX_RECIPIENTS })]);
        else setErrors([]);
        if (missingSubject.length > 0 || missingBody.length > 0 || total === 0 || total > MAX_RECIPIENTS) return;
        try {
            const count = await send.mutateAsync({ subject: subject.trim(), body, ...recipients });
            toast.success(t("sent", { count }));
            setRecipients({ users: [], emails: [] });
            setSubject("");
            setBody("");
            setAdded(null);
        } catch (error) {
            setErrors(errorMessages(error, t("sendFailed")));
        }
    }

    const busy = send.isPending;
    const groupOptions = options.data.groups.filter((g) => g.count > 0);

    return (
        <Form noValidate onSubmit={submit}>
            <p className="text-body-secondary">{t("intro")}</p>
            <fieldset className="mb-3">
                <legend className="form-label fs-6 mb-1">{t("addMany")}</legend>
                <div className="d-flex flex-wrap gap-2 align-items-end mb-1">
                    <div>
                        <Form.Label htmlFor={`${id}-group`} className="small mb-1">
                            {t("group")}
                        </Form.Label>
                        <Form.Select
                            id={`${id}-group`}
                            size="sm"
                            value={group}
                            disabled={busy || adding}
                            onChange={(e) => setGroup(e.target.value)}
                        >
                            <option value="">{t("anyGroup")}</option>
                            {groupOptions.map((g) => (
                                <option key={g.id} value={g.id}>
                                    {g.name} ({g.count})
                                </option>
                            ))}
                        </Form.Select>
                    </div>
                    <div>
                        <Form.Label htmlFor={`${id}-license`} className="small mb-1">
                            {t("license")}
                        </Form.Label>
                        <Form.Select
                            id={`${id}-license`}
                            size="sm"
                            value={license}
                            disabled={busy || adding}
                            onChange={(e) => setLicense(e.target.value)}
                        >
                            <option value="">{t("anyLicense")}</option>
                            {(licenses.data ?? []).map((l) => (
                                <option key={l.id} value={l.id}>
                                    {l.name}
                                </option>
                            ))}
                        </Form.Select>
                    </div>
                    <Button
                        variant="outline-primary"
                        size="sm"
                        onClick={addMany}
                        disabled={busy || adding || (group === "" && license === "")}
                    >
                        {t("addUsers")}
                    </Button>
                </div>
                <Form.Text as="p" className="mb-1">
                    {t("addManyHelp")}
                </Form.Text>
                <p role="status" className="small mb-0">
                    {added}
                </p>
            </fieldset>
            <FurtherRecipients
                id={`${id}-user`}
                title={t("recipients", { count: total })}
                help={t("recipientsHelp")}
                users={recipients.users}
                emails={recipients.emails}
                onChange={(value) => {
                    setRecipients(value);
                    setErrors([]);
                }}
                referees={everyone.map((u) => ({ id: u.id, user: u.id, name: u.name }))}
                disabled={busy}
            />
            <FormField id={`${id}-subject`} label={t("subject")} required errors={subjectErrors}>
                <Form.Control
                    value={subject}
                    maxLength={150}
                    disabled={busy}
                    isInvalid={subjectErrors.length > 0}
                    onChange={(e) => {
                        setSubject(e.target.value);
                        setSubjectErrors([]);
                    }}
                />
            </FormField>
            <FormField id={`${id}-body`} label={t("body")} help={t("bodyHelp")} required errors={bodyErrors}>
                <Form.Control
                    as="textarea"
                    rows={10}
                    value={body}
                    maxLength={20000}
                    disabled={busy}
                    isInvalid={bodyErrors.length > 0}
                    onChange={(e) => {
                        setBody(e.target.value);
                        setBodyErrors([]);
                    }}
                />
            </FormField>
            {errors.length > 0 && (
                <Alert variant="danger">
                    {errors.map((text) => (
                        <div key={text}>{text}</div>
                    ))}
                </Alert>
            )}
            <SubmitButton busy={busy} busyLabel={t("sending")}>
                <i className="bi bi-envelope" aria-hidden="true" /> {t("send")}
            </SubmitButton>
        </Form>
    );
}

export default MailForm;
