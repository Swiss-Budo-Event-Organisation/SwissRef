import DateField from "../../../components/DateField";
import { invalidDateMessage, isDay } from "../../../lib/helper";
import { FormEvent, Fragment, ReactNode, useId, useRef, useState } from "react";
import { Button, Form, Row } from "react-bootstrap";
import { useTranslation } from "react-i18next";
import { toast } from "react-toastify";
import i18n from "../../../i18n";
import FormField from "../../../components/FormField";
import CollapsibleCard from "../../../components/CollapsibleCard";
import SubmitButton from "../../../components/SubmitButton";
import { useFocusOnError } from "../../../hooks/useFocusOnError";
import { FieldErrors, fieldErrors } from "../../../lib/errors";
import ErrorSummary from "../../../components/ErrorSummary";

export type SectionValue = string | boolean | null | undefined;
export type SectionValues = Record<string, SectionValue>;

export type SectionField = {
    name: string;
    label: string;
    type?: "text" | "tel" | "date" | "email" | "switch" | "select";
    /** The choices of a select. */
    options?: { value: string; label: string }[];
    required?: boolean;
    autoComplete?: string;
    spellCheck?: boolean;
    autoCapitalize?: string;
    md?: number;
    help?: string;
    /** How the value is shown outside the edit mode. */
    display?: (value: SectionValue) => ReactNode;
    /** The key of the group the field belongs to, when the section has groups. */
    group?: string;
};

/** Part of a section, shown under its own subheading. */
export type SectionGroup = {
    key: string;
    title: string;
    /** A note shown below the group's fields. */
    help?: string;
};

type ProfileSectionProps = {
    title: string;
    fields: SectionField[];
    values: SectionValues;
    /** Save the edited values; a rejected request's field errors are shown. */
    onSave: (values: SectionValues) => Promise<unknown>;
    /** Errors found before saving, by field. */
    validate?: (values: SectionValues) => FieldErrors;
    /** Replaces the list of values outside the edit mode. */
    summary?: ReactNode;
    footer?: ReactNode;
    /** Splits the fields under subheadings, in this order; a group without fields is left out. */
    groups?: SectionGroup[];
    /** Shows the switches outside the edit mode as a list of ticked and unticked items instead of Yes/No rows. */
    switchList?: boolean;
    /** Whether the section starts open, as it does by default. */
    defaultOpen?: boolean;
    /** Whether the section is being edited; the page edits one at a time. */
    editing: boolean;
    /** Asks to edit the section. */
    onEdit: () => void;
    /** The title of another section being edited, which has to be saved or cancelled first. */
    blockedBy?: string | null;
    /** A field of the form was changed. */
    onChange?: () => void;
    /** The section was saved or the editing cancelled. */
    onDone: () => void;
};

function shown(field: SectionField, value: SectionValue): ReactNode {
    if (field.display) return field.display(value);
    if (field.type === "switch") return value ? i18n.t("yes") : i18n.t("no");
    if (field.type === "select")
        return field.options?.find((option) => option.value === value)?.label ?? String(value ?? "");
    return value ? String(value) : <span className="text-body-secondary">{i18n.t("notGiven")}</span>;
}

/** The fields under each group's subheading, or all fields under none when there are no groups. */
function grouped(fields: SectionField[], groups?: SectionGroup[]): [SectionGroup | null, SectionField[]][] {
    if (!groups) return [[null, fields]];
    return groups
        .map((group): [SectionGroup, SectionField[]] => [group, fields.filter((field) => field.group === group.key)])
        .filter(([, members]) => members.length > 0);
}

/** The switches of a group as a list: a tick for each one that is on, a muted dash for each that is off. */
function SwitchList({ fields, values }: { fields: SectionField[]; values: SectionValues }) {
    return (
        <ul className="list-unstyled mb-2">
            {fields
                .filter((field) => field.type === "switch")
                .map((field) => {
                    const on = Boolean(values[field.name]);
                    return (
                        <li key={field.name} className={on ? undefined : "text-body-secondary"}>
                            <i
                                className={`bi ${on ? "bi-check-circle-fill text-success" : "bi-dash-circle"} me-2`}
                                aria-hidden="true"
                            />
                            {field.label}
                            <span className="visually-hidden">: {i18n.t(on ? "yes" : "no")}</span>
                        </li>
                    );
                })}
        </ul>
    );
}

/** A group's subheading; the card's title is the h2. */
function Subheading({ group, first }: { group: SectionGroup | null; first: boolean }) {
    if (group === null) return null;
    return <h3 className={`h6 mb-2${first ? "" : " mt-3"}`}>{group.title}</h3>;
}

/** A group's note below its fields. */
function GroupHelp({ group }: { group: SectionGroup | null }) {
    if (!group?.help) return null;
    return <p className="text-body-secondary small mb-2">{group.help}</p>;
}

/**
 * A collapsible card of profile data. The Edit button in its header opens it as a
 * form to edit that part of the profile.
 */
function ProfileSection({
    title,
    fields,
    values,
    onSave,
    validate,
    summary,
    footer,
    groups,
    switchList = false,
    defaultOpen = true,
    editing,
    onEdit,
    onChange,
    onDone,
    blockedBy = null,
}: ProfileSectionProps) {
    const { t } = useTranslation(["user", "common"]);
    const [open, setOpen] = useState(defaultOpen);
    const [errors, setErrors] = useState<FieldErrors>({});
    const [saving, setSaving] = useState(false);
    const formRef = useRef<HTMLFormElement>(null);
    const hintId = useId();
    useFocusOnError(formRef, errors, Object.keys(errors).length > 0);

    function edit() {
        if (blockedBy !== null) {
            // Lead the user to the section that is open instead.
            const form = [...document.querySelectorAll<HTMLElement>("[data-profile-form]")].find(
                (element) => element.dataset.profileForm === blockedBy,
            );
            form?.querySelector<HTMLElement>("input, select, textarea")?.focus();
            return;
        }
        onEdit();
        setOpen(true);
    }

    function stopEditing() {
        setErrors({});
        onDone();
    }

    async function handleSubmit(event: FormEvent<HTMLFormElement>) {
        event.preventDefault();
        const form = new FormData(event.currentTarget);
        const data: SectionValues = {};
        for (const { name, type } of fields) {
            data[name] = type === "switch" ? form.get(name) === "on" : String(form.get(name) ?? "").trim();
        }
        const missing: FieldErrors = Object.fromEntries(
            fields
                .filter((field) => field.required && !data[field.name])
                .map(({ name }) => [name, [t("common:form.fieldRequired")]]),
        );
        const unreadable: FieldErrors = Object.fromEntries(
            fields
                .filter(({ name, type }) => type === "date" && data[name] && !isDay(String(data[name])))
                .map(({ name }) => [name, [invalidDateMessage()]]),
        );
        const found = { ...missing, ...unreadable, ...validate?.(data) };
        if (Object.keys(found).length) {
            setErrors(found);
            return;
        }
        setSaving(true);
        try {
            await onSave(data);
            toast.success(t("profile.saved", { section: title }));
            stopEditing();
        } catch (error) {
            setErrors(fieldErrors(error));
        } finally {
            setSaving(false);
        }
    }

    const id = (name: string) => `profile-${name}`;
    const hint = blockedBy !== null ? t("profile.blocked", { section: blockedBy }) : undefined;
    const pen = !editing && (
        <>
            <Button
                variant="outline-primary"
                size="sm"
                className={`text-nowrap${hint ? " opacity-50" : ""}`}
                aria-disabled={hint ? true : undefined}
                aria-describedby={hint ? hintId : undefined}
                title={hint}
                onClick={edit}
            >
                <i className="bi bi-pencil me-1" aria-hidden="true" />
                {t("common:actions.edit")} <span className="visually-hidden">{title}</span>
            </Button>
            {hint && (
                <span id={hintId} className="visually-hidden">
                    {hint}
                </span>
            )}
        </>
    );
    return (
        <CollapsibleCard title={title} open={open || editing} onToggle={setOpen} actions={pen}>
            {editing ? (
                <Form
                    ref={formRef}
                    onSubmit={handleSubmit}
                    onChange={onChange}
                    noValidate
                    aria-label={title}
                    data-profile-form={title}
                >
                    <ErrorSummary messages={errors.general} />
                    {grouped(fields, groups).map(([group, members], index) => (
                        <Fragment key={group?.key ?? ""}>
                            <Subheading group={group} first={index === 0} />
                            <Row>
                                {members.map((field) =>
                                    field.type === "switch" ? (
                                        <Form.Group key={field.name} className="mb-2" controlId={id(field.name)}>
                                            <Form.Check
                                                type="switch"
                                                name={field.name}
                                                label={field.label}
                                                defaultChecked={Boolean(values[field.name])}
                                                disabled={saving}
                                            />
                                        </Form.Group>
                                    ) : (
                                        <FormField
                                            key={field.name}
                                            id={id(field.name)}
                                            label={field.label}
                                            md={field.md ?? 12}
                                            errors={errors[field.name]}
                                            required={field.required}
                                            help={field.help}
                                        >
                                            {field.type === "select" ? (
                                                <Form.Select
                                                    name={field.name}
                                                    defaultValue={String(values[field.name] ?? "")}
                                                    isInvalid={Boolean(errors[field.name])}
                                                    disabled={saving}
                                                >
                                                    {field.options?.map(({ value, label }) => (
                                                        <option key={value} value={value}>
                                                            {label}
                                                        </option>
                                                    ))}
                                                </Form.Select>
                                            ) : field.type === "date" ? (
                                                <DateField
                                                    name={field.name}
                                                    autoComplete={field.autoComplete}
                                                    defaultValue={String(values[field.name] ?? "")}
                                                    isInvalid={Boolean(errors[field.name])}
                                                    disabled={saving}
                                                />
                                            ) : (
                                                <Form.Control
                                                    name={field.name}
                                                    type={field.type ?? "text"}
                                                    autoComplete={field.autoComplete}
                                                    spellCheck={field.spellCheck}
                                                    autoCapitalize={field.autoCapitalize}
                                                    defaultValue={String(values[field.name] ?? "")}
                                                    isInvalid={Boolean(errors[field.name])}
                                                    disabled={saving}
                                                />
                                            )}
                                        </FormField>
                                    ),
                                )}
                            </Row>
                            <GroupHelp group={group} />
                        </Fragment>
                    ))}
                    <div className="d-flex gap-2">
                        <Button variant="secondary" onClick={stopEditing} disabled={saving}>
                            {t("common:actions.cancel")}
                        </Button>
                        <SubmitButton busy={saving} busyLabel={t("common:saving")}>
                            {t("common:actions.save")}
                        </SubmitButton>
                    </div>
                </Form>
            ) : (
                <>
                    {summary ?? (
                        <>
                            {grouped(fields, groups).map(([group, members], index) => (
                                <Fragment key={group?.key ?? ""}>
                                    <Subheading group={group} first={index === 0} />
                                    {switchList && members.some((field) => field.type === "switch") && (
                                        <SwitchList fields={members} values={values} />
                                    )}
                                    <dl className="row mb-0">
                                        {members
                                            .filter((field) => !switchList || field.type !== "switch")
                                            .map((field) => (
                                                <Fragment key={field.name}>
                                                    <dt className="col-sm-4">{field.label}</dt>
                                                    <dd className="col-sm-8">{shown(field, values[field.name])}</dd>
                                                </Fragment>
                                            ))}
                                    </dl>
                                    <GroupHelp group={group} />
                                </Fragment>
                            ))}
                        </>
                    )}
                    {footer}
                </>
            )}
        </CollapsibleCard>
    );
}

export default ProfileSection;
