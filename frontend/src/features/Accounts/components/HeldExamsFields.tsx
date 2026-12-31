import DateField from "../../../components/DateField";
import { Alert, Button, Col, Form, Row } from "react-bootstrap";
import { useTranslation } from "react-i18next";
import { LicenseType } from "../../../lib/types";
import { HeldExamination } from "../utils/Accounts";
import { emptyExamRow, ExamRow } from "../utils/HeldExams";

type Props = {
    rows: ExamRow[];
    onChange: (rows: ExamRow[]) => void;
    /** The licenses that may be chosen, undefined while loading. */
    licenses: LicenseType[] | undefined;
    /** Whether the licenses could not be loaded. */
    failed?: boolean;
};

/**
 * Examinations a person already passed, each with a license and a date, as
 * recorded when an account is approved or a user is created.
 */
function HeldExamsFields({ rows, onChange, licenses, failed = false }: Props) {
    const { t } = useTranslation(["accounts", "common"]);
    const update = (key: number, change: Partial<HeldExamination>) =>
        onChange(rows.map((row) => (row.key === key ? { ...row, ...change } : row)));
    return (
        <>
            {failed && <Alert variant="warning">{t("exams.licensesFailed")}</Alert>}
            {rows.length === 0 && <p className="text-body-secondary small">{t("exams.none")}</p>}
            {rows.map((row, index) => (
                <Row
                    key={row.key}
                    className="g-2 mb-2 align-items-end"
                    aria-label={t("exams.number", { number: index + 1 })}
                    role="group"
                >
                    <Col md={5}>
                        <Form.Label htmlFor={`exam-license-${row.key}`} className="small">
                            {t("exams.license")}
                        </Form.Label>
                        <Form.Select
                            id={`exam-license-${row.key}`}
                            value={row.license}
                            onChange={(e) => update(row.key, { license: Number(e.target.value) })}
                        >
                            <option value={0}>{t("common:select.choose")}</option>
                            {(licenses ?? []).map((l) => (
                                <option key={l.id} value={l.id}>
                                    {l.name}
                                </option>
                            ))}
                        </Form.Select>
                    </Col>
                    <Col md={4}>
                        <Form.Label htmlFor={`exam-date-${row.key}`} className="small">
                            {t("exams.date")}
                        </Form.Label>
                        <DateField
                            id={`exam-date-${row.key}`}
                            value={row.date}
                            onChange={(date) => update(row.key, { date })}
                        />
                    </Col>
                    <Col md={2}>
                        <Button
                            variant="outline-danger"
                            className="w-100"
                            aria-label={t("exams.remove", { number: index + 1 })}
                            onClick={() => onChange(rows.filter((r) => r.key !== row.key))}
                        >
                            {t("common:actions.remove")}
                        </Button>
                    </Col>
                </Row>
            ))}
            <Button
                variant="outline-primary"
                size="sm"
                disabled={failed}
                onClick={() => onChange([...rows, emptyExamRow()])}
            >
                <i className="bi bi-plus me-1" aria-hidden="true" /> {t("exams.add")}
            </Button>
        </>
    );
}

export default HeldExamsFields;
