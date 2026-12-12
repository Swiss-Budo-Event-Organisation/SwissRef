import { FormEvent, useState } from "react";
import { Alert, Form } from "react-bootstrap";
import CollapsibleCard from "../../../../components/CollapsibleCard";
import { useTranslation } from "react-i18next";
import { toast } from "react-toastify";
import SubmitButton from "../../../../components/SubmitButton";
import { changePassword, errorMessage } from "../../../../lib/allauth";
import { passwordHelp } from "../../../Accounts/utils/Accounts";
import FormField from "../../../../components/FormField";

type PasswordErrors = { current?: string; new?: string; repeat?: string; other?: string };

function Password() {
    const { t } = useTranslation(["auth", "common"]);
    const [errors, setErrors] = useState<PasswordErrors>({});
    const [busy, setBusy] = useState(false);

    async function submit(event: FormEvent<HTMLFormElement>) {
        event.preventDefault();
        const form = event.currentTarget;
        const data = new FormData(form);
        const current = String(data.get("current_password") ?? "");
        const next = String(data.get("new_password") ?? "");
        if (next !== String(data.get("repeat_password") ?? "")) {
            setErrors({ repeat: t("security.password.mismatch") });
            return;
        }
        setBusy(true);
        setErrors({});
        try {
            const res = await changePassword(current, next);
            if (res.status === 200) {
                form.reset();
                toast.success(t("security.password.changed"));
                return;
            }
            const byField = (param: string) =>
                res.errors
                    ?.filter((e) => e.param === param)
                    .map((e) => e.message)
                    .join(" ") || undefined;
            const fieldErrors = { current: byField("current_password"), new: byField("new_password") };
            setErrors({
                ...fieldErrors,
                other:
                    fieldErrors.current || fieldErrors.new
                        ? undefined
                        : errorMessage(res, t("security.password.failed")),
            });
        } catch {
            setErrors({ other: t("security.password.failed") });
        } finally {
            setBusy(false);
        }
    }

    return (
        <CollapsibleCard title={t("password")} defaultOpen>
            <Form onSubmit={submit} noValidate>
                {errors.other && <Alert variant="danger">{errors.other}</Alert>}
                <FormField
                    id="current-password"
                    label={t("security.password.current")}
                    required
                    errors={errors.current ? [errors.current] : undefined}
                >
                    <Form.Control
                        name="current_password"
                        type="password"
                        autoComplete="current-password"
                        required
                        disabled={busy}
                        isInvalid={Boolean(errors.current)}
                    />
                </FormField>
                <FormField
                    id="new-password"
                    label={t("security.password.new")}
                    required
                    help={passwordHelp()}
                    errors={errors.new ? [errors.new] : undefined}
                >
                    <Form.Control
                        name="new_password"
                        type="password"
                        autoComplete="new-password"
                        required
                        disabled={busy}
                        isInvalid={Boolean(errors.new)}
                    />
                </FormField>
                <FormField
                    id="repeat-password"
                    label={t("security.password.repeat")}
                    required
                    errors={errors.repeat ? [errors.repeat] : undefined}
                >
                    <Form.Control
                        name="repeat_password"
                        type="password"
                        autoComplete="new-password"
                        required
                        disabled={busy}
                        isInvalid={Boolean(errors.repeat)}
                    />
                </FormField>
                <p className="small text-body-secondary">{t("security.password.logsOut")}</p>
                <SubmitButton busy={busy} busyLabel={t("security.password.changing")}>
                    {t("security.password.change")}
                </SubmitButton>
            </Form>
        </CollapsibleCard>
    );
}

export default Password;
