import DateField from "../../../components/DateField";
import DateTimeField from "../../../components/DateTimeField";
import { ChangeEvent } from "react";
import { Button, ButtonGroup, Card, Form, Row } from "react-bootstrap";
import { useTranslation } from "react-i18next";
import { LicenseType, RefereeOptionType } from "../../../lib/types";
import { extractDay, isDay } from "../../../lib/helper";
import MultiSelectDropdown from "../../../components/MultiSelectDropdown";
import { useConfirm } from "../../../hooks/useConfirm";
import {
    categoryOptions,
    CategoryType,
    CompetitionDayForm,
    dayHasContent,
    FieldErrors,
    nowLocal,
} from "../utils/EventForm";
import FormField from "../../../components/FormField";

type Options = {
    categories: CategoryType[];
    referees: RefereeOptionType[];
    licenses: LicenseType[];
};

type CompetitionDayFieldsProps = {
    day: CompetitionDayForm;
    index: number;
    errors: FieldErrors;
    options: Options;
    disabled: boolean;
    canRemove: boolean;
    onChange: (patch: Partial<CompetitionDayForm>) => void;
    onCopy: () => void;
    onRemove: () => void;
};

function CompetitionDayFields({
    day,
    index,
    errors,
    options,
    disabled,
    canRemove,
    onChange,
    onCopy,
    onRemove,
}: CompetitionDayFieldsProps) {
    const { t } = useTranslation(["events", "common"]);
    const { confirm, dialog } = useConfirm();
    const id = (field: string) => `day-${day.key}-${field}`;
    const text = (field: keyof CompetitionDayForm) => ({
        value: day[field] as string,
        onChange: (e: ChangeEvent<HTMLInputElement | HTMLSelectElement | HTMLTextAreaElement>) =>
            onChange({ [field]: e.target.value }),
        isInvalid: Boolean(errors[field]),
        disabled,
    });

    const date = (field: "date" | "applicationOpen" | "applicationClose") => ({
        value: day[field],
        onChange: (value: string) => onChange({ [field]: value }),
        isInvalid: Boolean(errors[field]),
        disabled,
    });

    function changeMinimumLevel(e: ChangeEvent<HTMLSelectElement>) {
        // Most competitions want the minimum level, so preselect it.
        const value = e.target.value;
        onChange(day.desiredLevel || !value ? { minimumLevel: value } : { minimumLevel: value, desiredLevel: value });
    }

    const title = t("day.title", { number: index + 1 });

    /** An empty new day goes right away; otherwise its details would be lost. */
    async function remove() {
        if (dayHasContent(day)) {
            const confirmed = await confirm({
                title: t("day.removeTitle", { title }),
                body: day.id ? t("day.removeSaved") : t("day.removeNew"),
                confirmLabel: t("day.remove"),
            });
            if (!confirmed) return;
        }
        onRemove();
    }

    return (
        <Card className="mb-4" as="section" aria-label={title}>
            <Card.Header className="d-flex flex-wrap align-items-center justify-content-between gap-2">
                <h3 className="h6 mb-0">
                    {title}
                    {isDay(day.date) && (
                        <span className="text-body-secondary fw-normal">
                            <span aria-hidden="true"> · </span>
                            {extractDay(day.date)}
                        </span>
                    )}
                </h3>
                <ButtonGroup size="sm">
                    <Button
                        variant="outline-primary"
                        onClick={onCopy}
                        disabled={disabled}
                        aria-label={t("day.copyLabel", { title })}
                    >
                        {/* Short on phones; the accessible name stays complete. */}
                        <i className="bi bi-copy" aria-hidden="true" /> {t("common:copy.copy")}
                        <span className="d-none d-sm-inline"> {t("day.toNextDay")}</span>
                    </Button>
                    {canRemove && (
                        <Button
                            variant="outline-danger"
                            onClick={remove}
                            disabled={disabled}
                            aria-label={t("day.removeName", { title })}
                        >
                            <i className="bi bi-trash" aria-hidden="true" /> {t("common:actions.remove")}
                        </Button>
                    )}
                </ButtonGroup>
            </Card.Header>
            <Card.Body>
                <Row>
                    <FormField id={id("date")} label={t("day.date")} required md={4} errors={errors.date}>
                        <DateField {...date("date")} />
                    </FormField>
                    <FormField id={id("start")} label={t("day.start")} required md={4} errors={errors.startTime}>
                        <Form.Control type="time" {...text("startTime")} />
                    </FormField>
                    <FormField id={id("end")} label={t("day.end")} required md={4} errors={errors.endTime}>
                        <Form.Control type="time" {...text("endTime")} />
                    </FormField>
                </Row>

                <FormField id={id("category")} label={t("day.categories")} required errors={errors.category}>
                    <MultiSelectDropdown
                        id={id("category")}
                        options={categoryOptions(options.categories)}
                        selected={day.category}
                        onChange={(category) => onChange({ category })}
                        searchPlaceholder={t("day.searchCategories")}
                        isInvalid={Boolean(errors.category)}
                        disabled={disabled}
                    />
                </FormField>

                <Row>
                    <FormField id={id("invitor")} label={t("day.invitor")} required md={6} errors={errors.invitor}>
                        <Form.Select {...text("invitor")}>
                            <option value="">{t("common:select.choose")}</option>
                            {options.referees.map((r) => (
                                <option key={r.id} value={r.id}>
                                    {r.name}
                                </option>
                            ))}
                        </Form.Select>
                    </FormField>
                </Row>

                <Row>
                    <FormField
                        id={id("minimum-level")}
                        label={t("day.minimumLevel")}
                        md={6}
                        errors={errors.minimumLevel}
                    >
                        <Form.Select {...text("minimumLevel")} onChange={changeMinimumLevel}>
                            <option value="">{t("day.noLicense")}</option>
                            {options.licenses.map((l) => (
                                <option key={l.id} value={l.id}>
                                    {l.name}
                                </option>
                            ))}
                        </Form.Select>
                    </FormField>
                    <FormField
                        id={id("desired-level")}
                        label={t("day.desiredLevel")}
                        required
                        md={6}
                        errors={errors.desiredLevel}
                    >
                        <Form.Select {...text("desiredLevel")}>
                            <option value="">{t("common:select.choose")}</option>
                            {options.licenses.map((l) => (
                                <option key={l.id} value={l.id}>
                                    {l.name}
                                </option>
                            ))}
                        </Form.Select>
                    </FormField>
                </Row>

                <Row>
                    <FormField id={id("mats")} label={t("day.mats")} md={4} errors={errors.competitionFields}>
                        <Form.Control type="number" min={0} max={25} {...text("competitionFields")} />
                    </FormField>
                    <FormField id={id("referees")} label={t("day.referees")} md={4} errors={errors.referees}>
                        <Form.Control type="number" min={0} max={100} {...text("referees")} />
                    </FormField>
                    <FormField id={id("observers")} label={t("day.observers")} md={4} errors={errors.observers}>
                        <Form.Control type="number" min={0} max={25} {...text("observers")} />
                    </FormField>
                </Row>

                <Form.Check
                    type="switch"
                    className="mb-3"
                    id={id("application")}
                    label={t("day.application")}
                    checked={day.application}
                    onChange={(e) => onChange({ application: e.target.checked })}
                    disabled={disabled}
                />
                {day.application && (
                    <Row>
                        <FormField
                            id={id("application-open")}
                            label={t("day.applicationOpen")}
                            md={6}
                            errors={errors.applicationOpen}
                            help={t("day.applicationOpenHelp")}
                        >
                            <DateTimeField {...date("applicationOpen")}>
                                <Button
                                    variant="outline-primary"
                                    onClick={() => onChange({ applicationOpen: nowLocal() })}
                                    disabled={disabled}
                                    title={t("day.nowTitle")}
                                >
                                    {t("day.now")}
                                </Button>
                            </DateTimeField>
                        </FormField>
                        <FormField
                            id={id("application-close")}
                            label={t("day.applicationClose")}
                            md={6}
                            errors={errors.applicationClose}
                            help={t("day.applicationCloseHelp")}
                        >
                            <DateTimeField {...date("applicationClose")} />
                        </FormField>
                    </Row>
                )}

                <FormField id={id("info")} label={t("day.info")} errors={errors.info}>
                    <Form.Control as="textarea" rows={2} placeholder={t("day.infoPlaceholder")} {...text("info")} />
                </FormField>
            </Card.Body>
            {dialog}
        </Card>
    );
}

export default CompetitionDayFields;
