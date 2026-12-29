import { FormEvent, useEffect, useMemo, useRef, useState } from "react";
import { currentLanguage, type Language } from "../../../i18n";
import { Link, useNavigate } from "react-router-dom";
import { Alert, Form, Row } from "react-bootstrap";
import { useTranslation } from "react-i18next";
import { toast } from "react-toastify";
import FormField from "../../../components/FormField";
import LoadingIndicator from "../../../components/LoadingIndicator";
import SubmitButton from "../../../components/SubmitButton";
import { useConfirm } from "../../../hooks/useConfirm";
import { useFocusOnError } from "../../../hooks/useFocusOnError";
import { useLicenseQuery } from "../../../hooks/useQueries";
import HeldExamsFields from "../../Accounts/components/HeldExamsFields";
import LanguageOptions from "./LanguageOptions";
import { ExamRow, examsIncomplete, heldExaminations } from "../../Accounts/utils/HeldExams";
import { FieldErrors, fieldErrors } from "../../../lib/errors";
import { useUnsavedChangesGuard } from "../../../hooks/useUnsavedChangesGuard";
import { useHasPermission } from "../../../hooks/usePermissions";
import { useCreateUserMutation, useCreateUserOptionsQuery } from "../hooks/useUserAdminQueries";
import { ADD_USERS, NewUserData } from "../utils/Users";
import ErrorSummary from "../../../components/ErrorSummary";

type TextField = Exclude<keyof NewUserData, "examinations" | "language">;

const FIELDS: { name: TextField; type: string; required: boolean; help?: "emailHelp" | "usernameHelp" }[] = [
    { name: "first_name", type: "text", required: true },
    { name: "last_name", type: "text", required: true },
    { name: "email", type: "email", required: true, help: "emailHelp" },
    { name: "username", type: "text", required: false, help: "usernameHelp" },
];

/**
 * Creates a user from the name and e-mail address, for those who may add
 * users. The user is approved at once and gets an e-mail with a link to
 * set their password, then completes their profile on the first login.
 * Examinations they already passed may be recorded with them, for the
 * licenses the creator may record (see the API). The e-mails are written
 * in the language chosen, by default the one the creator sees.
 */
function CreateUserForm() {
    const { t } = useTranslation(["users", "accounts", "common"]);
    const allowed = useHasPermission(ADD_USERS);
    const [errors, setErrors] = useState<FieldErrors>({});
    const [saving, setSaving] = useState(false);
    const [exams, setExams] = useState<ExamRow[]>([]);
    const formRef = useRef<HTMLFormElement>(null);
    useFocusOnError(formRef, errors, Object.keys(errors).length > 0);
    const navigate = useNavigate();
    // Asks before leaving with entries; once the user is created, it leaves to the list.
    const [changed, setChanged] = useState(false);
    const [created, setCreated] = useState(false);
    const { confirm, dialog } = useConfirm();
    useUnsavedChangesGuard(changed && !created, confirm);
    useEffect(() => {
        if (created) navigate("/users");
    }, [created, navigate]);
    const options = useCreateUserOptionsQuery(allowed === true);
    const create = useCreateUserMutation();
    const licenses = useLicenseQuery();
    const examinable = useMemo(() => {
        const ids = options.data?.examinable_licenses;
        return ids && licenses.data ? licenses.data.filter((l) => ids.includes(l.id)) : undefined;
    }, [options.data, licenses.data]);

    if (allowed === undefined) return <LoadingIndicator />;
    if (!allowed) return <Alert variant="warning">{t("create.forbidden")}</Alert>;

    const incomplete = examsIncomplete(exams);
    // The section is left out for those who may record no examination.
    const showExams = options.isError || licenses.isError || (examinable?.length ?? 0) > 0;

    async function handleSubmit(event: FormEvent<HTMLFormElement>) {
        event.preventDefault();
        if (incomplete) return;
        const form = new FormData(event.currentTarget);
        const data = {
            ...Object.fromEntries(FIELDS.map(({ name }) => [name, String(form.get(name) ?? "").trim()])),
            examinations: heldExaminations(exams),
            language: String(form.get("language")) as Language,
        } as NewUserData;
        setSaving(true);
        setErrors({});
        try {
            const created = await create.mutateAsync(data);
            toast.success(
                t("create.done", { name: `${data.first_name} ${data.last_name}`, username: created.username }),
            );
            setCreated(true);
        } catch (error) {
            const found = fieldErrors(error);
            // Examination errors concern the section, not a single field.
            const { examinations, ...rest } = found;
            setErrors(examinations ? { ...rest, general: [...(rest.general ?? []), ...examinations] } : rest);
            setSaving(false);
        }
    }

    return (
        <>
            <p className="text-body-secondary">{t("create.intro")}</p>
            <Form
                ref={formRef}
                onSubmit={handleSubmit}
                onChange={() => setChanged(true)}
                noValidate
                className="mt-3"
                aria-label={t("common:titles.addUser")}
            >
                <ErrorSummary messages={errors.general} />
                <Row xs={1} md={2}>
                    {FIELDS.map(({ name, type, required, help }) => (
                        <FormField
                            key={name}
                            id={`new-user-${name}`}
                            label={t(`common:fields.${name}`)}
                            errors={errors[name]}
                            required={required}
                            help={help && t(`create.${help}`)}
                        >
                            <Form.Control
                                name={name}
                                type={type}
                                autoComplete="off"
                                required={required}
                                isInvalid={Boolean(errors[name])}
                                disabled={saving}
                            />
                        </FormField>
                    ))}
                    <FormField
                        id="new-user-language"
                        label={t("common:fields.language")}
                        errors={errors.language}
                        help={t("create.languageHelp")}
                    >
                        <Form.Select
                            name="language"
                            defaultValue={currentLanguage()}
                            isInvalid={Boolean(errors.language)}
                            disabled={saving}
                        >
                            <LanguageOptions />
                        </Form.Select>
                    </FormField>
                </Row>
                {showExams && (
                    <fieldset className="mb-4">
                        <legend className="h6">{t("accounts:approve.exams")}</legend>
                        <p className="small text-body-secondary">{t("create.examsHelp")}</p>
                        <HeldExamsFields
                            rows={exams}
                            onChange={(rows) => {
                                setExams(rows);
                                setChanged(true);
                            }}
                            licenses={examinable}
                            failed={options.isError || licenses.isError}
                        />
                    </fieldset>
                )}
                <div className="d-flex flex-wrap align-items-center gap-2">
                    <Link to="/users" className="btn btn-secondary">
                        {t("common:actions.cancel")}
                    </Link>
                    <SubmitButton
                        busy={saving}
                        busyLabel={t("create.creating")}
                        disabled={incomplete}
                        aria-describedby={incomplete ? "new-user-exams-hint" : undefined}
                    >
                        {t("create.submit")}
                    </SubmitButton>
                    {incomplete && (
                        <Form.Text id="new-user-exams-hint">{t("accounts:approve.examsIncomplete")}</Form.Text>
                    )}
                </div>
            </Form>
            {dialog}
        </>
    );
}

export default CreateUserForm;
