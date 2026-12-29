import { FormEvent, useContext, useRef, useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { Link, useNavigate } from "react-router-dom";
import { Alert, Form, Row } from "react-bootstrap";
import { Trans, useTranslation } from "react-i18next";
import FormField from "../../../components/FormField";
import SubmitButton from "../../../components/SubmitButton";
import { useFocusOnError } from "../../../hooks/useFocusOnError";
import { useFormToken } from "../../../hooks/useFormToken";
import { UserContext } from "../../../layouts/UserContext";
import { isLoggedIn, login } from "../../../lib/allauth";
import { getUser } from "../../../lib/auth";
import { guardFields } from "../../../lib/guard";
import { passwordHelp, setPassword } from "../utils/Accounts";
import { FieldErrors, fieldErrors } from "../../../lib/errors";
import ErrorSummary from "../../../components/ErrorSummary";

type State = { name: "form" } | { name: "login"; username: string; onboarded: boolean };

/**
 * Sets a password with the link from an invitation or one a staff member
 * sent, then logs in with it. Invited users go on to complete their
 * profile; others to the start page.
 */
function SetPasswordForm({ token }: { token: string | null }) {
    const { t } = useTranslation(["accounts", "common"]);
    const [errors, setErrors] = useState<FieldErrors>({});
    const [saving, setSaving] = useState(false);
    const [state, setState] = useState<State>({ name: "form" });
    const formRef = useRef<HTMLFormElement>(null);
    useFocusOnError(formRef, errors, Object.keys(errors).length > 0);
    const { setUser } = useContext(UserContext);
    const queryClient = useQueryClient();
    const navigate = useNavigate();
    // The login right after the password is set is guarded like the login form.
    const { token: formToken } = useFormToken("login");

    if (!token) {
        return (
            <>
                <h1>{t("common:titles.setPassword")}</h1>
                <Alert variant="warning">{t("setPassword.incomplete")}</Alert>
            </>
        );
    }

    async function handleSubmit(event: FormEvent<HTMLFormElement>) {
        event.preventDefault();
        const form = new FormData(event.currentTarget);
        const password = String(form.get("password") ?? "");
        const password_repeat = String(form.get("password_repeat") ?? "");
        if (password !== password_repeat) {
            setErrors({ password_repeat: [t("passwordMismatch")] });
            return;
        }
        setSaving(true);
        setErrors({});
        let username: string;
        let onboarded: boolean;
        try {
            ({ username, onboarded } = (await setPassword({ token: token as string, password, password_repeat })).data);
        } catch (error) {
            const found = fieldErrors(error);
            // A bad link concerns the whole form, not a field.
            const { token: tokenErrors, ...rest } = found;
            setErrors(tokenErrors ? { ...rest, general: tokenErrors } : rest);
            setSaving(false);
            return;
        }
        try {
            const res = await login(username, password, guardFields(form, formToken));
            if (isLoggedIn(res)) {
                // Whoever was logged in before is forgotten.
                queryClient.clear();
                setUser({ id: getUser(res.meta?.access_token), isAuthenticated: true });
                navigate(onboarded ? "/" : "/onboarding", { replace: true });
                return;
            }
        } catch {
            /* Logging in is offered below. */
        }
        setSaving(false);
        setState({ name: "login", username, onboarded });
    }

    if (state.name === "login") {
        return (
            <>
                <h1>{t("common:titles.setPassword")}</h1>
                <Alert variant="success">
                    <Trans
                        t={t}
                        i18nKey={state.onboarded ? "setPassword.done" : "setPassword.doneOnboarding"}
                        values={{ username: state.username }}
                        components={{ strong: <strong /> }}
                    />
                </Alert>
                <Link to="/login">{t("common:nav.login")}</Link>
            </>
        );
    }

    return (
        <>
            <h1>{t("common:titles.setPassword")}</h1>
            <p className="text-body-secondary">{t("setPassword.intro")}</p>
            <Form
                ref={formRef}
                onSubmit={handleSubmit}
                noValidate
                className="mt-3"
                aria-label={t("common:titles.setPassword")}
            >
                <ErrorSummary messages={errors.general} />
                <Row xs={1} md={2}>
                    <FormField
                        id="set-password"
                        label={t("register.fields.password")}
                        errors={errors.password}
                        required
                        help={passwordHelp()}
                    >
                        <Form.Control
                            name="password"
                            type="password"
                            autoComplete="new-password"
                            required
                            isInvalid={Boolean(errors.password)}
                            disabled={saving}
                        />
                    </FormField>
                    <FormField
                        id="set-password-repeat"
                        label={t("register.fields.password_repeat")}
                        errors={errors.password_repeat}
                        required
                    >
                        <Form.Control
                            name="password_repeat"
                            type="password"
                            autoComplete="new-password"
                            required
                            isInvalid={Boolean(errors.password_repeat)}
                            disabled={saving}
                        />
                    </FormField>
                </Row>
                <SubmitButton busy={saving} busyLabel={t("common:saving")}>
                    {t("setPassword.submit")}
                </SubmitButton>
            </Form>
        </>
    );
}

export default SetPasswordForm;
