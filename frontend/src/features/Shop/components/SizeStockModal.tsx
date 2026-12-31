import { useState } from "react";
import { Form } from "react-bootstrap";
import { useTranslation } from "react-i18next";
import { toast } from "react-toastify";
import DateField from "../../../components/DateField";
import FormField from "../../../components/FormField";
import { FieldErrors, fieldErrors } from "../../../lib/errors";
import { formatNumericDate, today } from "../../../lib/helper";
import { useStockSettingsMutation } from "../hooks/useShopQueries";
import { sizeName, StockRow } from "../utils/Stock";
import BookingModal from "./BookingModal";

/** Sets the minimum stock of a size and when more of it is expected. */
function SizeStockModal({ row, onClose }: { row: StockRow; onClose: () => void }) {
    const { t } = useTranslation(["shop", "common"]);
    const save = useStockSettingsMutation(row.id);
    const [minimum, setMinimum] = useState(String(row.minimum));
    const [expectedOn, setExpectedOn] = useState<string | null>(row.expected_on ?? "");
    const [errors, setErrors] = useState<FieldErrors>({});

    async function submit() {
        if (expectedOn === null) {
            setErrors({ expected_on: [t("common:date.invalid", { example: formatNumericDate(today()) })] });
            return;
        }
        setErrors({});
        try {
            await save.mutateAsync({ minimum: Number(minimum), expected_on: expectedOn || null });
            toast.success(t("stock.saved"));
            onClose();
        } catch (error) {
            setErrors(fieldErrors(error));
        }
    }

    return (
        <BookingModal
            title={sizeName(row)}
            submitLabel={t("common:actions.save")}
            errors={errors}
            busy={save.isPending}
            onSubmit={submit}
            onClose={onClose}
        >
            <FormField
                id="stock-minimum"
                label={t("stock.minimum")}
                errors={errors.minimum}
                help={t("stock.minimumHelp")}
            >
                <Form.Control
                    type="number"
                    inputMode="numeric"
                    min={0}
                    value={minimum}
                    onChange={(e) => setMinimum(e.target.value)}
                    isInvalid={Boolean(errors.minimum)}
                />
            </FormField>
            <FormField
                id="stock-expected"
                label={t("stock.expectedOn")}
                errors={errors.expected_on}
                help={t("stock.expectedHelp")}
            >
                <DateField value={expectedOn} onChange={setExpectedOn} isInvalid={Boolean(errors.expected_on)} />
            </FormField>
        </BookingModal>
    );
}

export default SizeStockModal;
