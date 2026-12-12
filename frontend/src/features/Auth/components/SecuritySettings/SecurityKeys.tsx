import { FormEvent, useState } from "react";
import { Alert, Badge, Button, Form, InputGroup, ListGroup } from "react-bootstrap";
import CollapsibleCard from "../../../../components/CollapsibleCard";
import { useTranslation } from "react-i18next";
import { toast } from "react-toastify";
import SubmitButton from "../../../../components/SubmitButton";
import {
    addWebAuthn,
    creationOptions,
    Authenticator,
    deleteWebAuthn,
    errorMessage,
    getWebAuthnCreationOptions,
    renameWebAuthn,
} from "../../../../lib/allauth";
import { createCredential, webauthnSupported } from "../../../../lib/webauthn";
import { useReloadAuthenticators } from "../../hooks/useAuthenticatorsQuery";
import { Confirm, date, Reauth } from "./shared";

function SecurityKey({
    authenticator,
    withReauth,
    confirm,
}: {
    authenticator: Authenticator;
    withReauth: Reauth;
    confirm: Confirm;
}) {
    const { t } = useTranslation(["auth", "common"]);
    const reload = useReloadAuthenticators();
    const [editing, setEditing] = useState(false);
    const [busy, setBusy] = useState<"renaming" | "removing" | null>(null);

    async function rename(event: FormEvent<HTMLFormElement>) {
        event.preventDefault();
        const name = String(new FormData(event.currentTarget).get("name") ?? "").trim();
        setBusy("renaming");
        try {
            const res = await withReauth(() => renameWebAuthn(authenticator.id!, name));
            if (res.status === 200) {
                setEditing(false);
                toast.success(t("security.keys.renamed", { name }));
                reload();
            } else {
                toast.error(errorMessage(res));
            }
        } finally {
            setBusy(null);
        }
    }

    async function remove() {
        if (
            !(await confirm({
                title: t("security.keys.removeTitle", { name: authenticator.name }),
                body: t("security.keys.removeBody"),
                confirmLabel: t("security.remove"),
            }))
        )
            return;
        setBusy("removing");
        try {
            const res = await withReauth(() => deleteWebAuthn([authenticator.id!]));
            if (res.status === 200) {
                toast.success(t("security.keys.removed", { name: authenticator.name }));
                reload();
            } else {
                toast.error(errorMessage(res));
            }
        } finally {
            setBusy(null);
        }
    }

    return (
        <ListGroup.Item>
            {editing ? (
                <Form onSubmit={rename}>
                    <InputGroup>
                        <Form.Control
                            name="name"
                            aria-label={t("security.keys.newName", { name: authenticator.name })}
                            defaultValue={authenticator.name}
                            maxLength={100}
                            required
                            disabled={busy !== null}
                            // Replaces the Rename button that had the focus.
                            // eslint-disable-next-line jsx-a11y-x/no-autofocus
                            autoFocus
                        />
                        <Button variant="secondary" onClick={() => setEditing(false)} disabled={busy !== null}>
                            {t("common:actions.cancel")}
                        </Button>
                        <SubmitButton
                            variant="outline-primary"
                            busy={busy === "renaming"}
                            busyLabel={t("common:saving")}
                        >
                            {t("common:actions.save")}
                        </SubmitButton>
                    </InputGroup>
                </Form>
            ) : (
                <div className="d-flex flex-wrap align-items-center gap-2">
                    <div className="me-auto">
                        <strong>{authenticator.name}</strong>{" "}
                        {authenticator.is_passwordless && (
                            <Badge bg="info" text="dark">
                                {t("security.keys.passkey")}
                            </Badge>
                        )}
                        <div className="small text-body-secondary">
                            {t("security.keys.status", {
                                created: date(authenticator.created_at),
                                used: date(authenticator.last_used_at),
                            })}
                        </div>
                    </div>
                    <Button
                        size="sm"
                        variant="outline-primary"
                        onClick={() => setEditing(true)}
                        aria-label={t("security.keys.renameName", { name: authenticator.name })}
                    >
                        {t("security.keys.rename")}
                    </Button>
                    <SubmitButton
                        type="button"
                        size="sm"
                        variant="outline-danger"
                        busy={busy === "removing"}
                        busyLabel={t("security.removing")}
                        onClick={remove}
                        aria-label={t("security.keys.removeName", { name: authenticator.name })}
                    >
                        {t("security.remove")}
                    </SubmitButton>
                </div>
            )}
        </ListGroup.Item>
    );
}

function SecurityKeys({ keys, withReauth, confirm }: { keys: Authenticator[]; withReauth: Reauth; confirm: Confirm }) {
    const { t } = useTranslation(["auth", "common"]);
    const reload = useReloadAuthenticators();
    const [busy, setBusy] = useState(false);
    const supported = webauthnSupported();

    async function add(event: FormEvent<HTMLFormElement>) {
        event.preventDefault();
        const form = event.currentTarget;
        const data = new FormData(form);
        const name = String(data.get("name") ?? "").trim();
        const passwordless = data.get("passwordless") === "on";
        setBusy(true);
        try {
            const options = await withReauth(() => getWebAuthnCreationOptions(passwordless));
            if (options.status !== 200) {
                toast.error(errorMessage(options));
                return;
            }
            const credential = await createCredential(creationOptions(options));
            const res = await withReauth(() => addWebAuthn(name, credential));
            if (res.status !== 200) {
                toast.error(errorMessage(res, t("security.keys.addFailed")));
                return;
            }
            form.reset();
            toast.success(
                res.meta?.recovery_codes_generated ? t("security.keys.addedWithCodes") : t("security.keys.added"),
            );
            reload();
        } catch {
            toast.error(t("security.keys.addFailed"));
        } finally {
            setBusy(false);
        }
    }

    return (
        <CollapsibleCard title={t("security.keys.title")} defaultOpen>
            <p>{t("security.keys.intro")}</p>
            {keys.length > 0 && (
                <ListGroup className="mb-3">
                    {keys.map((key) => (
                        <SecurityKey key={key.id} authenticator={key} withReauth={withReauth} confirm={confirm} />
                    ))}
                </ListGroup>
            )}
            {supported ? (
                <Form onSubmit={add}>
                    <Form.Label htmlFor="new-key-name">{t("security.keys.name")}</Form.Label>
                    <InputGroup className="mb-2">
                        <Form.Control
                            id="new-key-name"
                            name="name"
                            placeholder={t("security.keys.namePlaceholder")}
                            maxLength={100}
                            disabled={busy}
                        />
                        <SubmitButton variant="outline-primary" busy={busy} busyLabel={t("security.keys.adding")}>
                            {t("security.keys.add")}
                        </SubmitButton>
                    </InputGroup>
                    <Form.Check
                        id="passwordless"
                        name="passwordless"
                        defaultChecked
                        disabled={busy}
                        label={t("security.keys.asPasskey")}
                    />
                </Form>
            ) : (
                <Alert variant="secondary" className="mb-0">
                    {t("security.keys.unsupported")}
                </Alert>
            )}
        </CollapsibleCard>
    );
}

export default SecurityKeys;
