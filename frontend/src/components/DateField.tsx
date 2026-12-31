import { useRef, useState } from "react";
import { Button, Form, InputGroup } from "react-bootstrap";
import { useTranslation } from "react-i18next";
import { formatNumericDate, parseDate } from "../lib/helper";

type DateFieldProps = {
    /** The day as YYYY-MM-DD, "" for none, or null while the text names no day. */
    value: string | null;
    onChange: (value: string | null) => void;
    isInvalid?: boolean;
    "aria-describedby"?: string;
    "aria-required"?: boolean;
    "aria-invalid"?: boolean;
};

/**
 * A date typed and shown in the format of the language, with the browser's
 * calendar to pick from. A native date field would use the format of the
 * browser instead.
 */
function DateField({ value, onChange, isInvalid, ...aria }: DateFieldProps) {
    const { t } = useTranslation("common");
    // What was typed, until a day is picked from the calendar.
    const [typed, setTyped] = useState<string | null>(null);
    const picker = useRef<HTMLInputElement>(null);
    const text = typed ?? (value ? formatNumericDate(value) : "");

    return (
        <InputGroup>
            <Form.Control
                {...aria}
                value={text}
                placeholder={formatNumericDate("2026-12-31")}
                isInvalid={isInvalid}
                onChange={(e) => {
                    setTyped(e.target.value);
                    onChange(e.target.value.trim() ? parseDate(e.target.value) : "");
                }}
            />
            <Button
                variant="outline-secondary"
                aria-label={t("date.pick")}
                onClick={() => picker.current?.showPicker?.()}
            >
                <i className="bi bi-calendar3" aria-hidden="true" />
            </Button>
            {/* Only there to open the browser's calendar. */}
            <input
                ref={picker}
                type="date"
                className="visually-hidden"
                tabIndex={-1}
                aria-hidden="true"
                value={value ?? ""}
                onChange={(e) => {
                    setTyped(null);
                    onChange(e.target.value);
                }}
            />
        </InputGroup>
    );
}

export default DateField;
