import DateTimeField from "../../../components/DateTimeField";
import { ChangeEvent } from "react";
import { Button, Card, Form, Row } from "react-bootstrap";
import { useTranslation } from "react-i18next";
import FormField from "../../../components/FormField";
import { useConfirm } from "../../../hooks/useConfirm";
import { AccommodationForm, FieldErrors, ROOM_TYPES } from "../utils/EventForm";

type Props = {
    accommodation: AccommodationForm;
    index: number;
    errors: FieldErrors;
    disabled: boolean;
    onChange: (patch: Partial<AccommodationForm>) => void;
    onRemove: () => void;
};

/** An accommodation offered at the event, in the event form. */
function AccommodationFields({ accommodation, index, errors, disabled, onChange, onRemove }: Props) {
    const { t } = useTranslation(["events", "common"]);
    const { confirm, dialog } = useConfirm();
    const id = (field: string) => `accommodation-${accommodation.key}-${field}`;
    const field = (name: keyof AccommodationForm) => ({
        value: accommodation[name] as string,
        onChange: (e: ChangeEvent<HTMLInputElement | HTMLSelectElement | HTMLTextAreaElement>) =>
            onChange({ [name]: e.target.value }),
        isInvalid: Boolean(errors[name]),
        disabled,
    });
    const dateTime = (name: "start" | "end") => ({
        value: accommodation[name],
        onChange: (value: string) => onChange({ [name]: value }),
        isInvalid: Boolean(errors[name]),
        disabled,
    });
    const title = accommodation.name.trim() || t("accommodation.title", { number: index + 1 });

    async function remove() {
        if (accommodation.id !== null) {
            const confirmed = await confirm({
                title: t("accommodation.removeTitle", { title }),
                body: t("accommodation.removeSaved"),
                confirmLabel: t("common:actions.remove"),
            });
            if (!confirmed) return;
        }
        onRemove();
    }

    return (
        <Card className="mb-3" as="section" aria-label={title}>
            <Card.Header className="d-flex flex-wrap align-items-center justify-content-between gap-2">
                <h3 className="h6 mb-0">{title}</h3>
                <Button
                    size="sm"
                    variant="outline-danger"
                    onClick={remove}
                    disabled={disabled}
                    aria-label={t("accommodation.removeName", { title })}
                >
                    <i className="bi bi-trash" aria-hidden="true" /> {t("common:actions.remove")}
                </Button>
            </Card.Header>
            <Card.Body>
                <Row>
                    <FormField id={id("name")} label={t("accommodation.name")} required md={8} errors={errors.name}>
                        <Form.Control type="text" {...field("name")} />
                    </FormField>
                    <FormField id={id("type")} label={t("accommodation.type")} md={4} errors={errors.type}>
                        <Form.Select {...field("type")}>
                            {ROOM_TYPES.map(({ value, name }) => (
                                <option key={value} value={String(value)}>
                                    {t(`roomType.${name}`)}
                                </option>
                            ))}
                        </Form.Select>
                    </FormField>
                </Row>
                <Row>
                    <FormField id={id("start")} label={t("accommodation.checkIn")} md={6} errors={errors.start}>
                        <DateTimeField {...dateTime("start")} />
                    </FormField>
                    <FormField id={id("end")} label={t("accommodation.checkOut")} md={6} errors={errors.end}>
                        <DateTimeField {...dateTime("end")} />
                    </FormField>
                </Row>
                <Row>
                    <FormField id={id("street")} label={t("form.street")} required md={9} errors={errors.street}>
                        <Form.Control type="text" autoComplete="off" {...field("street")} />
                    </FormField>
                    <FormField id={id("house-number")} label={t("form.number")} md={3} errors={errors.houseNumber}>
                        <Form.Control type="text" {...field("houseNumber")} />
                    </FormField>
                </Row>
                <Row>
                    <FormField id={id("area-code")} label={t("form.areaCode")} md={3} errors={errors.areaCode}>
                        <Form.Control type="text" inputMode="numeric" {...field("areaCode")} />
                    </FormField>
                    <FormField id={id("city")} label={t("form.city")} required md={5} errors={errors.city}>
                        <Form.Control type="text" {...field("city")} />
                    </FormField>
                    <FormField id={id("country")} label={t("form.country")} md={4} errors={errors.country}>
                        <Form.Control type="text" {...field("country")} />
                    </FormField>
                </Row>
                <FormField
                    id={id("info")}
                    label={t("accommodation.info")}
                    help={t("accommodation.infoHelp")}
                    errors={errors.info}
                >
                    <Form.Control as="textarea" rows={2} {...field("info")} />
                </FormField>
            </Card.Body>
            {dialog}
        </Card>
    );
}

export default AccommodationFields;
