import { Button, Form, InputGroup } from "react-bootstrap";
import { useTranslation } from "react-i18next";
import { Variant } from "../utils/Shop";

/** A size in the form; `key` tells the rows apart, also the new ones. */
export type SizeRow = Variant & { key: number };

type SizeFieldsProps = {
    rows: SizeRow[];
    onChange: (rows: SizeRow[]) => void;
    errors?: string[];
    disabled: boolean;
};

/** The sizes of an item: added, named, ordered, switched off and removed. */
function SizeFields({ rows, onChange, errors, disabled }: SizeFieldsProps) {
    const { t } = useTranslation("shop");
    const change = (key: number, values: Partial<Variant>) =>
        onChange(rows.map((row) => (row.key === key ? { ...row, ...values } : row)));
    const move = (from: number, to: number) => {
        const next = [...rows];
        next.splice(to, 0, ...next.splice(from, 1));
        onChange(next);
    };

    return (
        <fieldset className="mb-3" aria-describedby="sizes-help">
            <legend className="h5">{t("form.sizes")}</legend>
            <Form.Text id="sizes-help" className="d-block mb-2" muted>
                {t("form.sizesHelp")}
            </Form.Text>
            {errors && (
                <div className="text-danger small mb-2" tabIndex={-1} data-error-summary>
                    {errors.join(" ")}
                </div>
            )}
            {rows.map((row, index) => {
                const number = index + 1;
                return (
                    <div key={row.key} className="d-flex flex-wrap align-items-center gap-2 mb-2">
                        <InputGroup className="w-auto">
                            <Form.Control
                                aria-label={t("form.size", { number })}
                                value={row.size}
                                maxLength={20}
                                htmlSize={10}
                                onChange={(e) => change(row.key, { size: e.target.value })}
                                disabled={disabled}
                            />
                            <Button
                                variant="outline-secondary"
                                aria-label={t("form.moveUp", { number })}
                                onClick={() => move(index, index - 1)}
                                disabled={disabled || index === 0}
                            >
                                <i className="bi bi-arrow-up" aria-hidden="true" />
                            </Button>
                            <Button
                                variant="outline-secondary"
                                aria-label={t("form.moveDown", { number })}
                                onClick={() => move(index, index + 1)}
                                disabled={disabled || index === rows.length - 1}
                            >
                                <i className="bi bi-arrow-down" aria-hidden="true" />
                            </Button>
                            <Button
                                variant="outline-danger"
                                aria-label={t("form.removeSize", { number })}
                                onClick={() => onChange(rows.filter((entry) => entry.key !== row.key))}
                                disabled={disabled}
                            >
                                <i className="bi bi-trash" aria-hidden="true" />
                            </Button>
                        </InputGroup>
                        <Form.Check
                            id={`size-active-${row.key}`}
                            label={t("form.active")}
                            checked={row.active}
                            onChange={(e) => change(row.key, { active: e.target.checked })}
                            disabled={disabled}
                        />
                    </div>
                );
            })}
            <Button
                variant="outline-secondary"
                size="sm"
                onClick={() =>
                    onChange([...rows, { key: Math.max(0, ...rows.map((r) => r.key)) + 1, size: "", active: true }])
                }
                disabled={disabled}
            >
                {t("form.addSize")}
            </Button>
        </fieldset>
    );
}

export default SizeFields;
