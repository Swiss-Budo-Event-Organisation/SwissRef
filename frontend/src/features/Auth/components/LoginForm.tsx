import { FormEvent, useContext, useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { Alert, Button, Form } from "react-bootstrap";
import { useTranslation } from "react-i18next";
import BotCheck from "../../../components/BotCheck";
import Honeypot from "../../../components/Honeypot";
import SubmitButton from "../../../components/SubmitButton";
import { useFormToken } from "../../../hooks/useFormToken";
import { UserContext } from "../../../layouts/UserContext";
import {
    AllauthResponse,
    challengeRequired,
    errorMessage,
    hasError,
    isLoggedIn,
    login,
    mfaAuthenticate,
    mfaAuthenticateWebAuthn,
    passkeyLogin,
    pendingFlow,
} from "../../../lib/allauth";
import { getUser } from "../../../lib/auth";
import { guardFields } from "../../../lib/guard";
import { autofillSupported, webauthnSupported } from "../../../lib/webauthn";

type Step = { name: "password" } | { name: "mfa"; types: string[] };

/**
 * Login with username and password, then the second factor if the user set
 * one up. Users with a passkey may log in with it alone.
 *
 * The password login is guarded against bots (see lib/guard): after a few
 * failed attempts the next one also needs the automatic check, which then
 * runs in the background.
 */
function LoginForm({ next }: { next: string | null }) {
    const { t } = useTranslation(["auth", "common"]);
    const [step, setStep] = useState<Step>({ name: "password" });
    const [isLoading, setIsLoading] = useState(false);
    const [error, setError] = useState<string | null>(null);
    const [needsCheck, setNeedsCheck] = useState(false);
    const [solution, setSolution] = useState<string | null>(null);
    const [check, setCheck] = useState(0);
    const { token, reload } = useFormToken("login");
    const { setUser } = useContext(UserContext);
    const navigate = useNavigate();
    const destination = next ? "?next=" + next : "";

    function handle(res: AllauthResponse, fallback: string) {
        if (isLoggedIn(res)) {
            setUser({ id: getUser(res.meta?.access_token), isAuthenticated: true });
            navigate(next ? next : "/");
            return;
        }
        const flow = pendingFlow(res);
        if (res.status === 401 && flow?.id === "mfa_authenticate") {
            setStep({ name: "mfa", types: flow.types ?? [] });
            setError(null);
            return;
        }
        if (hasError(res, "form_expired")) reload();
        if (challengeRequired(res)) {
            // Each solution counts for one attempt.
            setNeedsCheck(true);
            setCheck((n) => n + 1);
        }
        setError(errorMessage(res, fallback));
    }

    async function run(action: () => Promise<AllauthResponse>, fallback: string) {
        setIsLoading(true);
        setError(null);
        try {
            handle(await action(), fallback);
        } catch {
            // Network errors or a cancelled passkey prompt.
            setError(fallback);
        } finally {
            setIsLoading(false);
        }
    }

    // Offer passkeys in the username field's autofill.
    useEffect(() => {
        if (step.name !== "password") return;
        const controller = new AbortController();
        autofillSupported().then((supported) => {
            if (!supported || controller.signal.aborted) return;
            passkeyLogin({ mediation: "conditional", signal: controller.signal })
                .then((res) => handle(res, t("errors.passkey")))
                .catch(() => {
                    /* Aborted or dismissed. */
                });
        });
        return () => controller.abort();
        // eslint-disable-next-line react-hooks/exhaustive-deps
    }, [step.name]);

    function submitPassword(event: FormEvent<HTMLFormElement>) {
        event.preventDefault();
        const data = new FormData(event.currentTarget);
        if (needsCheck && !solution) {
            setError(t("common:botCheck.runningLogin"));
            return;
        }
        const guard = guardFields(data, token, needsCheck ? solution : null);
        run(
            () => login(String(data.get("username") ?? ""), String(data.get("password") ?? ""), guard),
            t("errors.login"),
        );
    }

    function submitCode(event: FormEvent<HTMLFormElement>) {
        event.preventDefault();
        const data = new FormData(event.currentTarget);
        run(() => mfaAuthenticate(String(data.get("code") ?? "").trim()), t("errors.code"));
    }

    if (step.name === "mfa") {
        const canUseKey = step.types.includes("webauthn") && webauthnSupported();
        const canUseCode = step.types.includes("totp") || step.types.includes("recovery_codes");
        return (
            <div className="auth-card">
                <h1>{t("login.mfaTitle")}</h1>
                {error && (
                    <Alert variant="danger" className="mt-4">
                        {error}
                    </Alert>
                )}
                {canUseCode && (
                    <Form onSubmit={submitCode} className="mt-4 d-grid">
                        <Form.Group className="mb-3">
                            <Form.Label htmlFor="code">
                                {step.types.includes("totp") ? t("code.appOrRecovery") : t("code.recovery")}
                            </Form.Label>
                            <Form.Control
                                name="code"
                                id="code"
                                autoComplete="one-time-code"
                                inputMode="numeric"
                                disabled={isLoading}
                                // The only field of this step, which the user just asked for.
                                // eslint-disable-next-line jsx-a11y-x/no-autofocus
                                autoFocus
                            />
                        </Form.Group>
                        <SubmitButton busy={isLoading} busyLabel={t("login.verifying")}>
                            {t("login.verify")}
                        </SubmitButton>
                    </Form>
                )}
                {canUseKey && (
                    <Button
                        variant="outline-primary"
                        className="mt-3 w-100"
                        disabled={isLoading}
                        onClick={() => run(mfaAuthenticateWebAuthn, t("errors.securityKey"))}
                    >
                        {t("useKey")}
                    </Button>
                )}
                <div className="d-grid mt-3">
                    <Button
                        variant="outline-secondary"
                        onClick={() => {
                            setStep({ name: "password" });
                            setError(null);
                        }}
                    >
                        {t("login.back")}
                    </Button>
                </div>
            </div>
        );
    }

    return (
        <div className="auth-card">
            <h1>{t("login.title")}</h1>
            <Form onSubmit={submitPassword} className="mt-4">
                {error && <Alert variant="danger">{error}</Alert>}
                <Form.Group className="mb-3" controlId="username">
                    <Form.Label>{t("login.username")}</Form.Label>
                    <Form.Control
                        name="username"
                        type="text"
                        autoComplete="username webauthn"
                        autoCapitalize="none"
                        spellCheck={false}
                        disabled={isLoading}
                    />
                </Form.Group>
                <Form.Group className="mb-3" controlId="password">
                    <Form.Label>{t("password")}</Form.Label>
                    <Form.Control
                        name="password"
                        type="password"
                        autoComplete="current-password"
                        disabled={isLoading}
                    />
                </Form.Group>
                <Honeypot id="login-website" />
                {needsCheck && <BotCheck key={check} onSolved={setSolution} />}
                <div className="d-grid gap-2">
                    <SubmitButton busy={isLoading} busyLabel={t("login.loggingIn")}>
                        {t("login.submit")}
                    </SubmitButton>
                    {webauthnSupported() && (
                        <Button
                            variant="outline-primary"
                            disabled={isLoading}
                            onClick={() => run(() => passkeyLogin(), t("errors.passkey"))}
                        >
                            <i className="bi bi-key me-1" aria-hidden="true" /> {t("login.withPasskey")}
                        </Button>
                    )}
                    <Link to="/forgot-password" className="btn btn-outline-secondary">
                        {t("login.forgotPassword")}
                    </Link>
                </div>
                <p className="mt-4 mb-2 text-center">{t("login.noAccount")}</p>
                <div className="d-grid">
                    <Link to={"/register" + destination} className="btn btn-outline-secondary">
                        {t("login.register")}
                    </Link>
                </div>
            </Form>
        </div>
    );
}

export default LoginForm;
