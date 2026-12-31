import { useState } from "react";
import { Alert, Button, Form, InputGroup } from "react-bootstrap";
import { useTranslation } from "react-i18next";
import { toast } from "react-toastify";
import DateField from "../../../components/DateField";
import FormField from "../../../components/FormField";
import { FieldErrors, fieldErrors, flattenMessages, responseData } from "../../../lib/errors";
import { formatNumericDate, today } from "../../../lib/helper";
import { useBookDeliveryMutation } from "../hooks/useShopQueries";
import { sizeName, StockRow } from "../utils/Stock";
import BookingModal from "./BookingModal";

type Line = { key: number; variant: string; quantity: string };

/** Books what arrived: the day, a note and how many of each size. */
function DeliveryModal({ rows, onClose }: { rows: StockRow[]; onClose: () => void }) {
    const { t } = useTranslation(["shop", "common"]);
    const book = useBookDeliveryMutation();
    const [receivedOn, setReceivedOn] = useState<string | null>(today);
    const [note, setNote] = useState("");
    const [lines, setLines] = useState<Line[]>([{ key: 0, variant: "", quantity: "" }]);
    const [errors, setErrors] = useState<FieldErrors>({});

    const change = (key: number, values: Partial<Line>) =>
        setLines(lines.map((line) => (line.key === key ? { ...line, ...values } : line)));

    async function submit() {
        if (receivedOn === null) {
            setErrors({ received_on: [t("common:date.invalid", { example: formatNumericDate(today()) })] });
            return;
        }
        setErrors({});
        try {
            await book.mutateAsync({
                received_on: receivedOn,
                note: note.trim(),
                // Lines left empty are not sent.
                lines: lines
                    .filter((line) => line.variant || line.quantity)
                    .map((line) => ({ variant: Number(line.variant), quantity: Number(line.quantity) })),
            });
            toast.success(t("delivery.booked"));
            onClose();
        } catch (error) {
            const found = fieldErrors(error);
            // The errors of the lines may be given per line.
            const data = responseData(error) as { lines?: unknown } | undefined;
            if (data?.lines) found.lines = [...new Set(flattenMessages(data.lines))];
            setErrors(found);
        }
    }

    return (
        <BookingModal
            title={t("stock.delivery")}
            submitLabel={t("delivery.book")}
            errors={errors}
            busy={book.isPending}
            onSubmit={submit}
            onClose={onClose}
        >
            <FormField id="delivery-date" label={t("delivery.receivedOn")} errors={errors.received_on} required>
                <DateField value={receivedOn} onChange={setReceivedOn} isInvalid={Boolean(errors.received_on)} />
            </FormField>
            <FormField id="delivery-note" label={t("delivery.note")} errors={errors.note}>
                <Form.Control value={note} maxLength={200} onChange={(e) => setNote(e.target.value)} />
            </FormField>
            <fieldset>
                <legend className="fs-6">{t("delivery.lines")}</legend>
                {errors.lines && (
                    <Alert variant="danger" tabIndex={-1} data-error-summary>
                        {errors.lines.join(" ")}
                    </Alert>
                )}
                {lines.map((line, index) => {
                    const number = index + 1;
                    return (
                        <InputGroup key={line.key} className="mb-2">
                            <Form.Select
                                aria-label={t("delivery.size", { number })}
                                value={line.variant}
                                onChange={(e) => change(line.key, { variant: e.target.value })}
                            >
                                <option value="">{t("common:select.choose")}</option>
                                {rows.map((row) => (
                                    <option key={row.id} value={row.id}>
                                        {sizeName(row)}
                                    </option>
                                ))}
                            </Form.Select>
                            <Form.Control
                                type="number"
                                inputMode="numeric"
                                min={1}
                                className="flex-grow-0"
                                style={{ width: "6rem" }}
                                aria-label={t("delivery.quantity", { number })}
                                value={line.quantity}
                                onChange={(e) => change(line.key, { quantity: e.target.value })}
                            />
                            <Button
                                variant="outline-danger"
                                aria-label={t("delivery.removeLine", { number })}
                                onClick={() => setLines(lines.filter((entry) => entry.key !== line.key))}
                                disabled={lines.length === 1}
                            >
                                <i className="bi bi-trash" aria-hidden="true" />
                            </Button>
                        </InputGroup>
                    );
                })}
                <Button
                    variant="outline-secondary"
                    size="sm"
                    onClick={() =>
                        setLines([
                            ...lines,
                            { key: Math.max(...lines.map((line) => line.key)) + 1, variant: "", quantity: "" },
                        ])
                    }
                >
                    {t("delivery.addLine")}
                </Button>
            </fieldset>
        </BookingModal>
    );
}

export default DeliveryModal;
