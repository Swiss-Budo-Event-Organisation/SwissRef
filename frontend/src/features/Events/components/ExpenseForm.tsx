import { useId, useState } from "react";
import { Button, Card, Form } from "react-bootstrap";
import { useTranslation } from "react-i18next";
import { toast } from "react-toastify";
import SubmitButton from "../../../components/SubmitButton";
import ExpenseSheet from "./ExpenseSheet";
import { downloadExpenseForm } from "../utils/Accommodation";

type Format = "pdf" | "xlsx";

/**
 * The expense form of an event for its admins, invitors and head referees:
 * enter the expenses of all referees, and download a PDF to print and an XLSX
 * file to edit, with the bank details of the referees only if asked for.
 */
function ExpenseForm({ event }: { event: number }) {
    const { t } = useTranslation(["events"]);
    const ibanId = useId();
    const addressId = useId();
    const [iban, setIban] = useState(false);
    const [address, setAddress] = useState(false);
    const [busy, setBusy] = useState<Format | null>(null);
    const [entering, setEntering] = useState(false);

    async function download(format: Format) {
        setBusy(format);
        try {
            await downloadExpenseForm(event, format, iban, address);
        } catch {
            toast.error(t("expenses.downloadFailed"));
        } finally {
            setBusy(null);
        }
    }

    return (
        <Card className="mt-4" as="section" aria-labelledby={`${ibanId}-title`}>
            <Card.Body>
                <Card.Title as="h2" className="h5" id={`${ibanId}-title`}>
                    {t("expenses.title")}
                </Card.Title>
                <p className="text-body-secondary">{t("expenses.intro")}</p>
                <Form.Check
                    id={addressId}
                    type="checkbox"
                    className="mb-2"
                    label={t("expenses.address")}
                    checked={address}
                    onChange={(e) => setAddress(e.target.checked)}
                />
                <Form.Check
                    id={ibanId}
                    type="checkbox"
                    className="mb-3"
                    label={t("expenses.iban")}
                    checked={iban}
                    onChange={(e) => setIban(e.target.checked)}
                />
                <div className="d-flex flex-wrap gap-2">
                    <Button variant="primary" onClick={() => setEntering(true)}>
                        <i className="bi bi-pencil-square" aria-hidden="true" /> {t("expenses.enter")}
                    </Button>
                    {(["pdf", "xlsx"] as const).map((format) => (
                        <SubmitButton
                            key={format}
                            type="button"
                            variant="outline-primary"
                            busy={busy === format}
                            busyLabel={t("expenses.downloading")}
                            onClick={() => download(format)}
                        >
                            <i className="bi bi-download" aria-hidden="true" /> {t(`expenses.${format}`)}
                        </SubmitButton>
                    ))}
                </div>
                {entering && <ExpenseSheet event={event} onHide={() => setEntering(false)} />}
            </Card.Body>
        </Card>
    );
}

export default ExpenseForm;
