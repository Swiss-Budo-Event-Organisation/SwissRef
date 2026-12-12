import { FormEvent, useState } from "react";
import { Alert, Button, Form } from "react-bootstrap";
import CollapsibleCard from "../../../../components/CollapsibleCard";
import { QRCodeSVG } from "qrcode.react";
import { Trans, useTranslation } from "react-i18next";
import { toast } from "react-toastify";
import CopyButton from "../../../../components/CopyButton";
import SubmitButton from "../../../../components/SubmitButton";
import { activateTOTP, Authenticator, deactivateTOTP, errorMessage, getTOTP } from "../../../../lib/allauth";
import FormField from "../../../../components/FormField";
import { useReloadAuthenticators } from "../../hooks/useAuthenticatorsQuery";
import { Confirm, date, Reauth } from "./shared";

function AuthenticatorApp({
    active,
    withReauth,
    confirm,
}: {
    active?: Authenticator;
    withReauth: Reauth;
    confirm: Confirm;
}) {
    const { t } = useTranslation(["auth", "common"]);
    const reload = useReloadAuthenticators();
    const [setup, setSetup] = useState<{ secret: string; url: string } | null>(null);
    const [error, setError] = useState<string | null>(null);
    const [starting, setStarting] = useState(false);
    const [activating, setActivating] = useState(false);
    const [removing, setRemoving] = useState(false);

    async function start() {
        setStarting(true);
        try {
            const res = await getTOTP();
            const meta = res.meta as { secret?: string; totp_url?: string } | undefined;
            if (res.status === 404 && meta?.secret && meta.totp_url) {
                setSetup({ secret: meta.secret, url: meta.totp_url });
            } else {
                toast.error(errorMessage(res, t("security.app.startFailed")));
            }
        } catch {
            toast.error(t("security.app.startFailed"));
        } finally {
            setStarting(false);
        }
    }

    async function activate(event: FormEvent<HTMLFormElement>) {
        event.preventDefault();
        const code = String(new FormData(event.currentTarget).get("code") ?? "").trim();
        setActivating(true);
        try {
            const res = await withReauth(() => activateTOTP(code));
            if (res.status === 200) {
                setSetup(null);
                setError(null);
                toast.success(t("security.app.added"));
                reload();
            } else {
                setError(errorMessage(res, t("errors.code")));
            }
        } catch {
            setError(t("security.app.checkFailed"));
        } finally {
            setActivating(false);
        }
    }

    async function deactivate() {
        if (
            !(await confirm({
                title: t("security.app.removeTitle"),
                body: t("security.app.removeBody"),
                confirmLabel: t("security.remove"),
            }))
        )
            return;
        setRemoving(true);
        try {
            const res = await withReauth(() => deactivateTOTP());
            if (res.status === 200) {
                toast.success(t("security.app.removed"));
                reload();
            } else {
                toast.error(errorMessage(res));
            }
        } finally {
            setRemoving(false);
        }
    }

    return (
        <CollapsibleCard title={t("security.app.title")} defaultOpen>
            {active ? (
                <>
                    <p>
                        {t("security.app.status", {
                            created: date(active.created_at),
                            used: date(active.last_used_at),
                        })}
                    </p>
                    <SubmitButton
                        type="button"
                        variant="outline-danger"
                        busy={removing}
                        busyLabel={t("security.removing")}
                        onClick={deactivate}
                    >
                        {t("security.remove")}
                    </SubmitButton>
                </>
            ) : setup ? (
                <Form onSubmit={activate}>
                    <p>{t("security.app.scan")}</p>
                    <div className="bg-white p-3 d-inline-block mb-3">
                        <QRCodeSVG value={setup.url} size={180} title={t("security.app.qr")} />
                    </div>
                    <p className="small mb-2">
                        <Trans
                            t={t}
                            i18nKey="security.app.openLink"
                            // The text of the link comes from the translation.
                            // eslint-disable-next-line jsx-a11y-x/anchor-has-content
                            components={{ anchor: <a href={setup.url} /> }}
                        />
                    </p>
                    <div className="small d-flex flex-wrap align-items-center gap-2 mb-3">
                        <span>
                            {t("security.app.byHand")} <code className="text-break">{setup.secret}</code>
                        </span>
                        <CopyButton text={setup.secret} what={t("security.app.key")} />
                    </div>
                    {error && <Alert variant="danger">{error}</Alert>}
                    <FormField id="totp-code" label={t("security.app.code")} required>
                        <Form.Control
                            name="code"
                            autoComplete="one-time-code"
                            inputMode="numeric"
                            maxLength={6}
                            required
                            disabled={activating}
                        />
                    </FormField>
                    <div className="d-flex flex-wrap gap-2">
                        <Button variant="secondary" onClick={() => setSetup(null)} disabled={activating}>
                            {t("common:actions.cancel")}
                        </Button>
                        <SubmitButton
                            variant="outline-primary"
                            busy={activating}
                            busyLabel={t("security.app.activating")}
                        >
                            {t("security.app.activate")}
                        </SubmitButton>
                    </div>
                </Form>
            ) : (
                <>
                    <p>{t("security.app.intro")}</p>
                    <SubmitButton
                        type="button"
                        variant="outline-primary"
                        busy={starting}
                        busyLabel={t("security.app.settingUp")}
                        onClick={start}
                    >
                        {t("security.app.setUp")}
                    </SubmitButton>
                </>
            )}
        </CollapsibleCard>
    );
}

export default AuthenticatorApp;
