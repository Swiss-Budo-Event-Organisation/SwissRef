import ModalHeader from "../../../components/ModalHeader";
import { FormEvent, useState } from "react";
import { Alert, Button, Form, Modal } from "react-bootstrap";
import { useTranslation } from "react-i18next";
import {
    AllauthResponse,
    errorMessage,
    Flow,
    mfaReauthenticate,
    reauthenticate,
    webauthnReauthenticate,
} from "../../../lib/allauth";
import { webauthnSupported } from "../../../lib/webauthn";
import SubmitButton from "../../../components/SubmitButton";

type Props = {
    flows: Flow[];
    onDone: (confirmed: boolean) => void;
};

/**
 * Asks the user to confirm it is them before a sensitive change: with the
 * password or a second factor, whichever allauth offers.
 */
function ReauthModal({ flows, onDone }: Props) {
    const { t } = useTranslation(["auth", "common"]);
    const [error, setError] = useState<string | null>(null);
    // The way of confirming that is being checked.
    const [checking, setChecking] = useState<"password" | "code" | "key" | null>(null);
    const busy = checking !== null;
    const byPassword = flows.some((flow) => flow.id === "reauthenticate");
    const mfaTypes = flows.find((flow) => flow.id === "mfa_reauthenticate")?.types ?? [];
    const byCode = mfaTypes.includes("totp") || mfaTypes.includes("recovery_codes");
    // Like the login: recovery codes always work, the app only once it is set up.
    const byApp = mfaTypes.includes("totp");
    const codeLabel = byPassword
        ? byApp
            ? t("code.orAppOrRecovery")
            : t("code.orRecovery")
        : byApp
          ? t("code.appOrRecovery")
          : t("code.recovery");
    const byKey = mfaTypes.includes("webauthn") && webauthnSupported();

    async function confirm(way: "password" | "code" | "key", action: () => Promise<AllauthResponse>, fallback: string) {
        setChecking(way);
        setError(null);
        try {
            const res = await action();
            if (res.status === 200) onDone(true);
            else setError(errorMessage(res, fallback));
        } catch {
            setError(fallback);
        } finally {
            setChecking(null);
        }
    }

    function field(event: FormEvent<HTMLFormElement>, name: string): string {
        event.preventDefault();
        return String(new FormData(event.currentTarget).get(name) ?? "");
    }

    return (
        <Modal show onHide={() => onDone(false)} centered aria-labelledby="reauth-title">
            <ModalHeader closeButton>
                <Modal.Title id="reauth-title">{t("reauth.title")}</Modal.Title>
            </ModalHeader>
            <Modal.Body>
                {error && <Alert variant="danger">{error}</Alert>}
                {byPassword && (
                    <Form
                        onSubmit={(e) => {
                            const value = field(e, "password");
                            confirm("password", () => reauthenticate(value), t("errors.password"));
                        }}
                    >
                        <Form.Group className="mb-3">
                            <Form.Label htmlFor="reauth-password">{t("password")}</Form.Label>
                            <Form.Control
                                id="reauth-password"
                                name="password"
                                type="password"
                                autoComplete="current-password"
                                disabled={busy}
                                // The first field of a dialog the user's action opened.
                                // eslint-disable-next-line jsx-a11y-x/no-autofocus
                                autoFocus
                            />
                        </Form.Group>
                        <SubmitButton
                            busy={checking === "password"}
                            busyLabel={t("reauth.checking")}
                            disabled={busy && checking !== "password"}
                        >
                            {t("reauth.confirm")}
                        </SubmitButton>
                    </Form>
                )}
                {byCode && (
                    <Form
                        className={byPassword ? "mt-4" : ""}
                        onSubmit={(e) => {
                            const value = field(e, "code").trim();
                            confirm("code", () => mfaReauthenticate(value), t("errors.code"));
                        }}
                    >
                        <Form.Group className="mb-3">
                            <Form.Label htmlFor="reauth-code">{codeLabel}</Form.Label>
                            <Form.Control
                                id="reauth-code"
                                name="code"
                                autoComplete="one-time-code"
                                inputMode="numeric"
                                disabled={busy}
                            />
                        </Form.Group>
                        <SubmitButton
                            variant="outline-primary"
                            busy={checking === "code"}
                            busyLabel={t("reauth.checking")}
                            disabled={busy && checking !== "code"}
                        >
                            {t("reauth.confirmWithCode")}
                        </SubmitButton>
                    </Form>
                )}
                {byKey && (
                    <SubmitButton
                        type="button"
                        variant="outline-primary"
                        className="mt-4"
                        busy={checking === "key"}
                        busyLabel={t("reauth.checking")}
                        disabled={busy && checking !== "key"}
                        onClick={() => confirm("key", webauthnReauthenticate, t("errors.securityKey"))}
                    >
                        {t("useKey")}
                    </SubmitButton>
                )}
            </Modal.Body>
            <Modal.Footer>
                <Button variant="secondary" onClick={() => onDone(false)} disabled={busy}>
                    {t("common:actions.cancel")}
                </Button>
            </Modal.Footer>
        </Modal>
    );
}

export default ReauthModal;
