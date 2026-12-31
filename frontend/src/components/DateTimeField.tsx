import { ReactNode, useId } from "react";
import { Form } from "react-bootstrap";
import { useTranslation } from "react-i18next";
import DateField, { DateFieldProps } from "./DateField";

type DateTimeFieldProps = Pick<
    DateFieldProps,
    "id" | "disabled" | "isInvalid" | "aria-describedby" | "aria-required" | "aria-invalid"
> & {
    /** "YYYY-MM-DDTHH:MM", "" for none; incomplete while the date or the time is missing. */
    value: string;
    onChange: (value: string) => void;
    /** Further controls at the end of the input group. */
    children?: ReactNode;
};

/** A date in the format of the language (see `DateField`) and a time of that day. */
function DateTimeField({ value, onChange, children, ...props }: DateTimeFieldProps) {
    const { t } = useTranslation("common");
    // Its own id: the one of the form group belongs to the date, which the label names.
    const timeId = useId();
    const split = value.lastIndexOf("T");
    const day = split < 0 ? value : value.slice(0, split);
    const time = split < 0 ? "" : value.slice(split + 1);
    const join = (nextDay: string, nextTime: string) => onChange(nextDay || nextTime ? `${nextDay}T${nextTime}` : "");

    return (
        <DateField {...props} value={day} onChange={(next) => join(next, time)}>
            <Form.Control
                id={timeId}
                type="time"
                style={{ minWidth: "7.5rem" }}
                aria-label={t("date.time")}
                value={time}
                disabled={props.disabled}
                isInvalid={props.isInvalid}
                onChange={(e) => join(day, e.target.value)}
            />
            {children}
        </DateField>
    );
}

export default DateTimeField;
