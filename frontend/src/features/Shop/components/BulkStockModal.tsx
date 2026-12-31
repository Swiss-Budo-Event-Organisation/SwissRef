import { useState } from "react";
import { Form } from "react-bootstrap";
import { useTranslation } from "react-i18next";
import { toast } from "react-toastify";
import DateField from "../../../components/DateField";
import FormField from "../../../components/FormField";
import { FieldErrors, fieldErrors } from "../../../lib/errors";
import { invalidDateMessage, isDay } from "../../../lib/helper";
import { useStockBulkMutation } from "../hooks/useShopQueries";
import BookingModal from "./BookingModal";

/** Sets the minimum stock or the expected delivery of several sizes at once. */
function BulkStockModal({ ids, onClose, onDone }: { ids: number[]; onClose: () => void; onDone: () => void }) {
    const { t } = useTranslation(["shop", "common"]);
    const save = useStockBulkMutation();
    const [setsMinimum, setSetsMinimum] = useState(false);
    const [setsExpected, setSetsExpected] = useState(false);
    const [minimum, setMinimum] = useState("0");
    const [expectedOn, setExpectedOn] = useState("");
    const [errors, setErrors] = useState<FieldErrors>({});

    async function submit() {
        if (!setsMinimum && !setsExpected) {
            setErrors({ general: [t("bulk.nothing")] });
            return;
        }
        if (setsExpected && expectedOn && !isDay(expectedOn)) {
            setErrors({ expected_on: [invalidDateMessage()] });
            return;
        }
        setErrors({});
        try {
            await save.mutateAsync({
                variants: ids,
                ...(setsMinimum && { minimum: Number(minimum) }),
                ...(setsExpected && { expected_on: expectedOn || null }),
            });
            toast.success(t("stock.saved"));
            onDone();
        } catch (error) {
            setErrors(fieldErrors(error));
        }
    }

    return (
        <BookingModal
            title={t("bulk.title", { count: ids.length })}
            submitLabel={t("common:actions.save")}
            errors={errors}
            busy={save.isPending}
            onSubmit={submit}
            onClose={onClose}
        >
            <Form.Check
                type="switch"
                id="bulk-sets-minimum"
                label={t("bulk.setMinimum")}
                checked={setsMinimum}
                onChange={(e) => setSetsMinimum(e.target.checked)}
                className="mb-2"
            />
            {setsMinimum && (
                <FormField id="bulk-minimum" label={t("stock.minimum")} errors={errors.minimum}>
                    <Form.Control
                        type="number"
                        inputMode="numeric"
                        min={0}
                        value={minimum}
                        onChange={(e) => setMinimum(e.target.value)}
                        isInvalid={Boolean(errors.minimum)}
                    />
                </FormField>
            )}
            <Form.Check
                type="switch"
                id="bulk-sets-expected"
                label={t("bulk.setExpected")}
                checked={setsExpected}
                onChange={(e) => setSetsExpected(e.target.checked)}
                className="mb-2"
            />
            {setsExpected && (
                <FormField
                    id="bulk-expected"
                    label={t("stock.expectedOn")}
                    errors={errors.expected_on}
                    help={t("bulk.expectedHelp")}
                >
                    <DateField value={expectedOn} onChange={setExpectedOn} isInvalid={Boolean(errors.expected_on)} />
                </FormField>
            )}
        </BookingModal>
    );
}

export default BulkStockModal;
