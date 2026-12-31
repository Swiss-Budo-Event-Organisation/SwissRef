import DateField from "../../../components/DateField";
import { invalidDateMessage, isDay } from "../../../lib/helper";
import ModalHeader from "../../../components/ModalHeader";
import { FormEvent, useRef, useState } from "react";
import { Alert, Button, Form, Modal, Row } from "react-bootstrap";
import FormField from "../../../components/FormField";
import { useTranslation } from "react-i18next";
import type { Language } from "../../../i18n";
import { toast } from "react-toastify";
import LoadingIndicator from "../../../components/LoadingIndicator";
import SubmitButton from "../../../components/SubmitButton";
import { useConfirm } from "../../../hooks/useConfirm";
import { useDirtyState } from "../../../hooks/useDirtyState";
import { useFocusOnError } from "../../../hooks/useFocusOnError";
import { FieldErrors, fieldErrors } from "../../../lib/errors";
import { useUnsavedChangesGuard } from "../../../hooks/useUnsavedChangesGuard";
import MultiSelectDropdown from "../../../components/MultiSelectDropdown";
import { useGroupsQuery } from "../../Accounts/hooks/useAccountQueries";
import { useManagedUserQuery, useUpdateManagedUserMutation } from "../hooks/useUserAdminQueries";
import LanguageOptions from "./LanguageOptions";
import SecuritySection from "./SecuritySection";
import AuditLog from "../../AuditLog/components/AuditLog";
import { USER_LOG_TYPES } from "../../AuditLog/utils/AuditLog";
import { ManagedUserData, ManagedUserType, UserProfileType } from "../utils/Users";
import LoadError from "../../../components/LoadError";

type FieldProps = {
    name: Exclude<keyof ManagedUserData, "language" | "groups">;
    type?: string;
    required?: boolean;
    md?: number;
};

const FIELDS: FieldProps[] = [
    { name: "first_name", md: 6 },
    { name: "last_name", md: 6 },
    { name: "username", required: true, md: 6 },
    { name: "email", type: "email", required: true, md: 6 },
    { name: "phone", type: "tel", md: 6 },
    { name: "mobile", type: "tel", md: 6 },
    { name: "dob", type: "date", md: 6 },
];

function initial(user: ManagedUserType): ManagedUserData {
    const { username, first_name, last_name, email, phone, mobile, dob, language, groups } = user;
    const data: ManagedUserData = {
        username,
        first_name,
        last_name,
        email,
        phone,
        mobile,
        dob,
        language: language ?? "",
    };
    // Only those who may assign groups get and send them.
    if (groups !== null) data.groups = groups;
    return data;
}

function EditUserForm({ user, onDone }: { user: ManagedUserType; onDone: () => void }) {
    const { t } = useTranslation(["users", "common"]);
    const [data, setData] = useState<ManagedUserData>(() => initial(user));
    const [errors, setErrors] = useState<FieldErrors>({});
    const formRef = useRef<HTMLFormElement>(null);
    useFocusOnError(formRef, errors, Object.keys(errors).length > 0);
    // Asks before leaving the page, e.g. with the browser's back button, with changes.
    const { confirm, dialog } = useConfirm();
    const { dirty } = useDirtyState(data);
    useUnsavedChangesGuard(dirty, confirm);
    const mutation = useUpdateManagedUserMutation(user.id, {
        onSuccess: () => {
            toast.success(t("edit.done", { name: data.first_name || data.username }));
            onDone();
        },
        onError: (error) => setErrors(fieldErrors(error)),
    });

    function submit(e: FormEvent) {
        e.preventDefault();
        const missing = FIELDS.filter(({ name, required }) => required && !String(data[name] ?? "").trim());
        const unreadable = Boolean(data.dob) && !isDay(data.dob ?? "");
        setErrors({
            ...Object.fromEntries(missing.map(({ name }) => [name, [t("common:form.fieldRequired")]])),
            ...(unreadable ? { dob: [invalidDateMessage()] } : {}),
        });
        if (missing.length === 0 && !unreadable) mutation.mutate({ ...data, dob: data.dob || null });
    }

    const general = errors.general ?? [];
    return (
        <Form ref={formRef} onSubmit={submit} noValidate aria-label={t("edit.label")}>
            <Modal.Body>
                <p className="small text-body-secondary">{t("edit.intro")}</p>
                {general.length > 0 && (
                    <Alert variant="danger" tabIndex={-1} data-error-summary>
                        {general.join(" ")}
                    </Alert>
                )}
                <Row>
                    {FIELDS.map(({ name, type = "text", required, md }) => (
                        <FormField
                            key={name}
                            id={`edit-user-${user.id}-${name}`}
                            label={t(`common:fields.${name}`)}
                            md={md}
                            required={required}
                            errors={errors[name]}
                        >
                            {type === "date" ? (
                                <DateField
                                    value={data[name] ?? ""}
                                    isInvalid={Boolean(errors[name]?.length)}
                                    onChange={(value) => setData((current) => ({ ...current, [name]: value }))}
                                />
                            ) : (
                                <Form.Control
                                    type={type}
                                    value={data[name] ?? ""}
                                    required={required}
                                    isInvalid={Boolean(errors[name]?.length)}
                                    onChange={(e) => setData((current) => ({ ...current, [name]: e.target.value }))}
                                />
                            )}
                        </FormField>
                    ))}
                    <FormField
                        id={`edit-user-${user.id}-language`}
                        label={t("common:fields.language")}
                        md={6}
                        help={t("edit.languageHelp")}
                        errors={errors.language}
                    >
                        <Form.Select
                            value={data.language}
                            isInvalid={Boolean(errors.language?.length)}
                            onChange={(e) =>
                                setData((current) => ({ ...current, language: e.target.value as Language }))
                            }
                        >
                            <LanguageOptions unset={data.language === "" ? t("edit.languageUnset") : undefined} />
                        </Form.Select>
                    </FormField>
                </Row>
                {data.groups !== undefined && (
                    <GroupsField
                        id={`edit-user-${user.id}-groups`}
                        selected={data.groups}
                        onChange={(groups) => setData((current) => ({ ...current, groups }))}
                        errors={errors.groups}
                    />
                )}
                {user.security && <SecuritySection user={user} security={user.security} />}
                <AuditLog className="mt-3" target={`auth.user:${user.id}`} types={USER_LOG_TYPES} />
                {dialog}
            </Modal.Body>
            <Modal.Footer>
                <Button variant="secondary" onClick={onDone}>
                    {t("common:actions.cancel")}
                </Button>
                <SubmitButton busy={mutation.isPending} busyLabel={t("common:saving")}>
                    {t("common:actions.save")}
                </SubmitButton>
            </Modal.Footer>
        </Form>
    );
}

/** The groups of the user, which grant them the groups' permissions. */
function GroupsField({
    id,
    selected,
    onChange,
    errors,
}: {
    id: string;
    selected: number[];
    onChange: (groups: number[]) => void;
    errors?: string[];
}) {
    const { t } = useTranslation(["users", "common"]);
    const groups = useGroupsQuery(true);
    const helpId = `${id}-help`;
    const errorId = `${id}-error`;
    const invalid = Boolean(errors?.length);
    return (
        <Form.Group className="mb-3">
            <Form.Label htmlFor={id}>{t("edit.groups")}</Form.Label>
            {groups.isLoading ? (
                <LoadingIndicator center={false} />
            ) : groups.isError ? (
                <Alert variant="warning" className="d-flex flex-wrap align-items-center gap-2 mb-0">
                    <span className="me-auto">{t("edit.groupsFailed")}</span>
                    <Button variant="outline-secondary" size="sm" onClick={() => groups.refetch()}>
                        {t("common:actions.tryAgain")}
                    </Button>
                </Alert>
            ) : (
                <>
                    <MultiSelectDropdown
                        id={id}
                        options={(groups.data ?? []).map((g) => ({ value: g.id, label: g.name }))}
                        selected={selected}
                        onChange={onChange}
                        placeholder={t("edit.noGroups")}
                        isInvalid={invalid}
                        aria-invalid={invalid || undefined}
                        aria-describedby={[helpId, invalid ? errorId : undefined].filter(Boolean).join(" ")}
                    />
                    {invalid && (
                        <Form.Control.Feedback type="invalid" id={errorId} className="d-block">
                            {errors?.join(" ")}
                        </Form.Control.Feedback>
                    )}
                    <Form.Text id={helpId}>{t("edit.groupsHelp")}</Form.Text>
                </>
            )}
        </Form.Group>
    );
}

/**
 * Edits another user's name, username and contact details, for those who
 * may change users. Staff members can also assign the user's groups and
 * reset their login security.
 */
function EditUserModal({ user, show, onHide }: { user: UserProfileType; show: boolean; onHide: () => void }) {
    const { t } = useTranslation(["users", "common"]);
    const query = useManagedUserQuery(user.id, show);
    const titleId = `edit-user-title-${user.id}`;
    return (
        <Modal show={show} onHide={onHide} aria-labelledby={titleId} size="lg">
            <ModalHeader closeButton>
                <Modal.Title id={titleId} as="h2" className="h5">
                    {t("edit.title", { name: user.name })}
                </Modal.Title>
            </ModalHeader>
            {query.isError && (
                <Modal.Body>
                    <LoadError className="mb-0" message={t("edit.loadFailed")} onRetry={() => query.refetch()} />
                </Modal.Body>
            )}
            {query.isPending && !query.isError && (
                <Modal.Body>
                    <LoadingIndicator />
                </Modal.Body>
            )}
            {query.data && <EditUserForm user={query.data} onDone={onHide} />}
        </Modal>
    );
}

export default EditUserModal;
