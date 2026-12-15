import ModalHeader from "../../../components/ModalHeader";
import { FormEvent, useId, useState } from "react";
import { Alert, Button, Form, Modal, Row } from "react-bootstrap";
import { useTranslation } from "react-i18next";
import FormField from "../../../components/FormField";
import SubmitButton from "../../../components/SubmitButton";
import {
    AccommodationOfferType,
    AccommodationRequestInput,
    AccommodationRequestType,
    EventType,
} from "../../../lib/types";
import {
    fitToOffer,
    formatWallTime,
    offerDays,
    requestErrors,
    requestForm,
    requestInput,
    RequestForm,
    RequestServerErrors,
} from "../utils/Accommodation";

type Props = {
    show: boolean;
    event: EventType;
    /** The saved request to change; without it the request comes with an application. */
    request?: AccommodationRequestType | null;
    /** The label of the button that sends the request, e.g. "Apply". */
    submitLabel: string;
    busy: boolean;
    /** The server's messages: those of a field next to it, the others above the buttons. */
    serverErrors?: RequestServerErrors;
    onSubmit: (input: AccommodationRequestInput) => void;
    onHide: () => void;
};

function OfferLabel({ offer }: { offer: AccommodationOfferType }) {
    const { t } = useTranslation("events");
    const address = [offer.address.street, offer.address.house_number].filter(Boolean).join(" ");
    const city = [offer.address.area_code, offer.address.city].filter(Boolean).join(" ");
    return (
        <>
            <span className="fw-semibold">{offer.name}</span>
            <span className="text-body-secondary"> · {offer.type_display}</span>
            <div className="small text-body-secondary">
                {[address, city].filter(Boolean).join(", ")}
                {(offer.start || offer.end) && (
                    <div>
                        {offer.start && t("request.checkIn", { time: formatWallTime(offer.start) })}
                        {offer.start && offer.end && " · "}
                        {offer.end && t("request.checkOut", { time: formatWallTime(offer.end) })}
                    </div>
                )}
                {offer.info && <div>{offer.info}</div>}
            </div>
        </>
    );
}

/**
 * Asks for the referee's accommodation at an event: one of the offers or
 * none, and the stay. Closing it sends nothing.
 */
function AccommodationRequestModal({
    show,
    event,
    request,
    submitLabel,
    busy,
    serverErrors = { fields: {}, general: [] },
    onSubmit,
    onHide,
}: Props) {
    const { t } = useTranslation(["events", "common"]);
    const titleId = useId();
    const [form, setForm] = useState<RequestForm>(() => requestForm(request, event));
    const [ownErrors, setErrors] = useState<Record<string, string>>({});
    // The form's own checks first, then what the server refused.
    const errors: Record<string, string> = { ...ownErrors };
    for (const [field, messages] of Object.entries(serverErrors.fields)) {
        if (!errors[field] && messages.length > 0) errors[field] = messages.join(" ");
    }
    const offers = event.accommodations ?? [];
    const withOffer = form.accommodation !== "" && form.accommodation !== "none";
    const chosen = offers.find((o) => String(o.id) === form.accommodation);
    // The date pickers offer only the days the accommodation is available.
    const { first, last } = offerDays(chosen);
    const limits = { min: first, max: last };

    function choose(value: string) {
        const offer = offers.find((o) => String(o.id) === value);
        setForm((prev) => fitToOffer({ ...prev, accommodation: value }, offer));
        setErrors({});
    }

    function submit(e: FormEvent) {
        e.preventDefault();
        const found = requestErrors(form, chosen, (key) => t(key as "request.choose"));
        setErrors(found);
        if (Object.keys(found).length === 0) onSubmit(requestInput(form));
    }

    return (
        <Modal show={show} onHide={busy ? undefined : onHide} aria-labelledby={titleId} size="lg">
            <Form noValidate onSubmit={submit}>
                <ModalHeader closeButton={!busy}>
                    <Modal.Title id={titleId}>{t("request.title", { name: event.name })}</Modal.Title>
                </ModalHeader>
                <Modal.Body>
                    <p>{t("request.intro")}</p>
                    <fieldset className="mb-3" aria-describedby={errors.accommodation ? `${titleId}-offer` : undefined}>
                        <legend className="form-label fs-6">{t("request.offer")}</legend>
                        {offers.map((offer) => (
                            <Form.Check
                                key={offer.id}
                                type="radio"
                                className="mb-2"
                                id={`${titleId}-offer-${offer.id}`}
                                name="accommodation"
                                value={String(offer.id)}
                                checked={form.accommodation === String(offer.id)}
                                onChange={() => choose(String(offer.id))}
                                isInvalid={Boolean(errors.accommodation)}
                                disabled={busy}
                                label={<OfferLabel offer={offer} />}
                            />
                        ))}
                        <Form.Check
                            type="radio"
                            id={`${titleId}-offer-none`}
                            name="accommodation"
                            value="none"
                            checked={form.accommodation === "none"}
                            onChange={() => choose("none")}
                            isInvalid={Boolean(errors.accommodation)}
                            disabled={busy}
                            label={t("request.none")}
                        />
                        {errors.accommodation && (
                            <div id={`${titleId}-offer`} className="invalid-feedback d-block">
                                {errors.accommodation}
                            </div>
                        )}
                    </fieldset>
                    {withOffer && (
                        <Row>
                            <FormField
                                id={`${titleId}-arrival`}
                                label={t("request.arrival")}
                                md={6}
                                errors={errors.arrival ? [errors.arrival] : undefined}
                            >
                                <Form.Control
                                    type="date"
                                    {...limits}
                                    value={form.arrival}
                                    isInvalid={Boolean(errors.arrival)}
                                    disabled={busy}
                                    onChange={(e) => setForm({ ...form, arrival: e.target.value })}
                                />
                            </FormField>
                            <FormField
                                id={`${titleId}-departure`}
                                label={t("request.departure")}
                                md={6}
                                errors={errors.departure ? [errors.departure] : undefined}
                            >
                                <Form.Control
                                    type="date"
                                    {...limits}
                                    value={form.departure}
                                    isInvalid={Boolean(errors.departure)}
                                    disabled={busy}
                                    onChange={(e) => setForm({ ...form, departure: e.target.value })}
                                />
                            </FormField>
                        </Row>
                    )}
                    <FormField
                        id={`${titleId}-remark`}
                        label={t("request.remark")}
                        help={t("request.remarkHelp")}
                        errors={errors.remark ? [errors.remark] : undefined}
                    >
                        <Form.Control
                            as="textarea"
                            rows={2}
                            isInvalid={Boolean(errors.remark)}
                            value={form.remark}
                            disabled={busy}
                            onChange={(e) => setForm({ ...form, remark: e.target.value })}
                        />
                    </FormField>
                    {serverErrors.general.length > 0 && (
                        <Alert variant="danger" className="mb-0">
                            {serverErrors.general.map((message) => (
                                <div key={message}>{message}</div>
                            ))}
                        </Alert>
                    )}
                </Modal.Body>
                <Modal.Footer>
                    <Button variant="secondary" onClick={onHide} disabled={busy}>
                        {t("common:actions.cancel")}
                    </Button>
                    <SubmitButton busy={busy} busyLabel={t("common:saving")}>
                        {submitLabel}
                    </SubmitButton>
                </Modal.Footer>
            </Form>
        </Modal>
    );
}

export default AccommodationRequestModal;
