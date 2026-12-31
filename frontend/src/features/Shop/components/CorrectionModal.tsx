import { useState } from "react";
import { Form } from "react-bootstrap";
import { useTranslation } from "react-i18next";
import { toast } from "react-toastify";
import FormField from "../../../components/FormField";
import { FieldErrors, fieldErrors } from "../../../lib/errors";
import { useBookCorrectionMutation } from "../hooks/useShopQueries";
import { sizeName, StockRow } from "../utils/Stock";
import BookingModal from "./BookingModal";

/** Changes the stock of one size for another reason than a delivery, such as the opening stock or a loss. */
function CorrectionModal({ rows, onClose }: { rows: StockRow[]; onClose: () => void }) {
    const { t } = useTranslation(["shop", "common"]);
    const book = useBookCorrectionMutation();
    const [variant, setVariant] = useState("");
    const [quantity, setQuantity] = useState("");
    const [reason, setReason] = useState("");
    const [change, setChange] = useState(false);
    const [errors, setErrors] = useState<FieldErrors>({});
    const state = rows.find((row) => row.id === Number(variant))?.state;

    async function submit() {
        setErrors({});
        try {
            await book.mutateAsync({
                variant: Number(variant) || (null as unknown as number),
                quantity: Number(quantity),
                reason: reason.trim(),
                ...(change && { available: state === "unavailable" }),
            });
            toast.success(t("correction.booked"));
            onClose();
        } catch (error) {
            setErrors(fieldErrors(error));
        }
    }

    return (
        <BookingModal
            title={t("stock.correction")}
            submitLabel={t("common:actions.save")}
            errors={errors}
            busy={book.isPending}
            onSubmit={submit}
            onClose={onClose}
        >
            <FormField id="correction-size" label={t("correction.size")} errors={errors.variant} required>
                <Form.Select
                    value={variant}
                    onChange={(e) => {
                        setVariant(e.target.value);
                        setChange(false);
                    }}
                    isInvalid={Boolean(errors.variant)}
                >
                    <option value="">{t("common:select.choose")}</option>
                    {rows.map((row) => (
                        <option key={row.id} value={row.id}>
                            {sizeName(row)}
                        </option>
                    ))}
                </Form.Select>
            </FormField>
            <FormField
                id="correction-quantity"
                label={t("correction.quantity")}
                errors={errors.quantity}
                help={t("correction.quantityHelp")}
                required
            >
                <Form.Control
                    type="number"
                    value={quantity}
                    onChange={(e) => setQuantity(e.target.value)}
                    isInvalid={Boolean(errors.quantity)}
                />
            </FormField>
            <FormField id="correction-reason" label={t("correction.reason")} errors={errors.reason} required>
                <Form.Control
                    value={reason}
                    maxLength={200}
                    onChange={(e) => setReason(e.target.value)}
                    isInvalid={Boolean(errors.reason)}
                />
            </FormField>
            {state && state !== "hidden" && (
                <Form.Check
                    type="checkbox"
                    id="correction-availability"
                    label={t(state === "unavailable" ? "correction.makeAvailable" : "correction.makeUnavailable")}
                    checked={change}
                    onChange={(e) => setChange(e.target.checked)}
                />
            )}
        </BookingModal>
    );
}

export default CorrectionModal;
