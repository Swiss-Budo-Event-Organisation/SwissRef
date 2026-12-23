import { FormEvent, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { Alert, Form, Row } from "react-bootstrap";
import { useTranslation } from "react-i18next";
import FormField from "../../../components/FormField";
import BotCheck from "../../../components/BotCheck";
import Honeypot from "../../../components/Honeypot";
import SubmitButton from "../../../components/SubmitButton";
import { useFocusOnError } from "../../../hooks/useFocusOnError";
import { useFormToken } from "../../../hooks/useFormToken";
import { guardFields } from "../../../lib/guard";
import { passwordHelp, register, RegistrationData } from "../utils/Accounts";
import { errorCode, FieldErrors, fieldErrors } from "../../../lib/errors";

const FIELDS: { name: keyof RegistrationData; type: string; autoComplete: string }[] = [
    { name: "first_name", type: "text", autoComplete: "given-name" },
    { name: "last_name", type: "text", autoComplete: "family-name" },
    { name: "username", type: "text", autoComplete: "username" },
    { name: "email", type: "email", autoComplete: "email" },
    { name: "password", type: "password", autoComplete: "new-password" },
    { name: "password_repeat", type: "password", autoComplete: "new-password" },
];

/**
 * Registration of a new account. The user confirms their address with the
 * link we e-mail them; then the account waits for a staff member's
 * approval. The form is guarded against bots (see lib/guard).
 */
function RegisterForm() {
    const { t } = useTranslation(["accounts", "auth", "common"]);
    const [errors, setErrors] = useState<FieldErrors>({});
    const [saving, setSaving] = useState(false);
    const [done, setDone] = useState(false);
    const [solution, setSolution] = useState<string | null>(null);
    const [check, setCheck] = useState(0);
    const formRef = useRef<HTMLFormElement>(null);
    const { token, reload } = useFormToken("register");
    useFocusOnError(formRef, errors, Object.keys(errors).length > 0);

    async function handleSubmit(event: FormEvent<HTMLFormElement>) {
        event.preventDefault();
        const form = new FormData(event.currentTarget);
        const data = Object.fromEntries(
            FIELDS.map(({ name }) => [name, String(form.get(name) ?? "")]),
        ) as RegistrationData;
        if (data.password !== data.password_repeat) {
            setErrors({ password_repeat: [t("passwordMismatch")] });
            return;
        }
        if (!solution) {
            setErrors({ general: [t("common:botCheck.running")] });
            return;
        }
        setSaving(true);
        try {
            await register(data, guardFields(form, token, solution));
            setDone(true);
        } catch (error) {
            // A form that expired, or a check that was not accepted, gets a fresh one.
            const code = errorCode(error);
            if (code === "form_expired") reload();
            if (code === "challenge_unsolved") setCheck((n) => n + 1);
            setErrors(fieldErrors(error));
        } finally {
            setSaving(false);
        }
    }

    if (done) {
        return (
            <>
                <h1>{t("common:titles.register")}</h1>
                <Alert variant="success" className="mt-4">
                    <Alert.Heading as="h2" className="h5">
                        {t("register.doneTitle")}
                    </Alert.Heading>
                    <p className="mb-0">{t("register.doneText")}</p>
                </Alert>
                <Link to="/login">{t("auth:login.back")}</Link>
            </>
        );
    }

    return (
        <>
            <h1>{t("common:titles.register")}</h1>
            <p className="text-body-secondary">{t("register.intro")}</p>
            <Form ref={formRef} onSubmit={handleSubmit} noValidate className="mt-3">
                {errors.general?.map((message) => (
                    <Alert key={message} variant="danger" tabIndex={-1} data-error-summary>
                        {message}
                    </Alert>
                ))}
                <Row xs={1} md={2}>
                    {FIELDS.map(({ name, type, autoComplete }) => (
                        <FormField
                            key={name}
                            id={`register-${name}`}
                            label={t(`register.fields.${name}`)}
                            errors={errors[name]}
                            required
                            help={name === "password" ? passwordHelp() : undefined}
                        >
                            <Form.Control
                                name={name}
                                type={type}
                                autoComplete={autoComplete}
                                required
                                isInvalid={Boolean(errors[name])}
                                disabled={saving}
                            />
                        </FormField>
                    ))}
                </Row>
                <Honeypot id="register-website" />
                <BotCheck key={check} onSolved={setSolution} />
                <p className="text-body-secondary">
                    {/* In a new tab, so the form keeps what was typed. */}
                    <Link to="/legal" target="_blank">
                        {t("register.privacy")}
                    </Link>
                </p>
                <SubmitButton busy={saving} busyLabel={t("register.registering")}>
                    {t("register.submit")}
                </SubmitButton>
                <p className="mt-4 mb-0">
                    {t("register.haveAccount")} <Link to="/login">{t("common:nav.login")}</Link>
                </p>
            </Form>
        </>
    );
}

export default RegisterForm;
