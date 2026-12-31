import { KeyboardEvent, ReactNode, useId, useRef, useState } from "react";
import { Button, Form, InputGroup } from "react-bootstrap";
import { useTranslation } from "react-i18next";
import { formatNumericDate, invalidDateMessage, isDay, readDate } from "../lib/helper";

export type DateFieldProps = {
    /** The day as YYYY-MM-DD, "" for none, or the typed text while it names no day. */
    value?: string;
    /** The first day of a field that keeps its value itself, as in a form read with `FormData`. */
    defaultValue?: string;
    onChange?: (value: string) => void;
    /** Reports only days and the empty field, e.g. to a filter. */
    onlyDays?: boolean;
    /** The name under which the value is sent with the form. */
    name?: string;
    id?: string;
    /** The first and last day the calendar offers. */
    min?: string;
    max?: string;
    size?: "sm";
    disabled?: boolean;
    autoComplete?: string;
    isInvalid?: boolean;
    "aria-label"?: string;
    "aria-describedby"?: string;
    "aria-required"?: boolean;
    "aria-invalid"?: boolean;
    /** Further controls at the end of the input group. */
    children?: ReactNode;
};

/** The day as the field writes it; other text as it is. */
const written = (value: string) => (isDay(value) ? formatNumericDate(value) : value);

/**
 * A date typed and shown in the format of the language, with the browser's
 * calendar to pick from. A native date field would use the format of the
 * browser instead.
 */
function DateField({
    value,
    defaultValue = "",
    onChange,
    onlyDays = false,
    name,
    id,
    min,
    max,
    size,
    disabled,
    autoComplete,
    isInvalid,
    children,
    ...aria
}: DateFieldProps) {
    const { t } = useTranslation("common");
    const [own, setOwn] = useState(defaultValue);
    const current = value ?? own;
    // What was typed, until the value changes from elsewhere.
    const [typed, setTyped] = useState<string | null>(null);
    const [seen, setSeen] = useState(current);
    if (current !== seen) {
        setSeen(current);
        if (typed !== null && readDate(typed) !== current) setTyped(null);
    }
    // A text naming no day is pointed out once the field is left, not while typing.
    const [left, setLeft] = useState(false);
    const picker = useRef<HTMLInputElement>(null);
    const text = typed ?? written(current);
    const read = readDate(text);
    const unreadable = left && read !== "" && !isDay(read);
    const messageId = useId();

    function change(next: string) {
        setOwn(next);
        if (!onlyDays || next === "" || isDay(next)) onChange?.(next);
    }

    return (
        <>
            <InputGroup size={size}>
                <Form.Control
                    {...aria}
                    id={id}
                    // Wide enough for a whole date; further controls wrap below on narrow screens.
                    style={{ minWidth: "8rem" }}
                    value={text}
                    placeholder={formatNumericDate("2026-12-31")}
                    disabled={disabled}
                    autoComplete={autoComplete}
                    isInvalid={isInvalid || unreadable}
                    aria-invalid={aria["aria-invalid"] || unreadable || undefined}
                    aria-describedby={
                        [aria["aria-describedby"], unreadable ? messageId : undefined].filter(Boolean).join(" ") ||
                        undefined
                    }
                    onChange={(e) => {
                        setLeft(false);
                        setTyped(e.target.value);
                        change(readDate(e.target.value));
                    }}
                    onBlur={() => setLeft(true)}
                    onKeyDown={(e: KeyboardEvent) => {
                        if (e.key === "Enter") setLeft(true);
                    }}
                />
                {/* Only there to open the browser's calendar. */}
                <input
                    ref={picker}
                    type="date"
                    className="visually-hidden"
                    tabIndex={-1}
                    aria-hidden="true"
                    min={min}
                    max={max}
                    value={isDay(current) ? current : ""}
                    onChange={(e) => {
                        setTyped(null);
                        change(e.target.value);
                    }}
                />
                <Button
                    variant="outline-secondary"
                    aria-label={t("date.pick")}
                    disabled={disabled}
                    onClick={() => picker.current?.showPicker?.()}
                >
                    <i className="bi bi-calendar3" aria-hidden="true" />
                </Button>
                {children}
            </InputGroup>
            {name && <input type="hidden" name={name} value={read} />}
            {/* A form's own message takes its place. */}
            {unreadable && !isInvalid && (
                <Form.Control.Feedback type="invalid" id={messageId} className="d-block">
                    {invalidDateMessage()}
                </Form.Control.Feedback>
            )}
        </>
    );
}

export default DateField;
