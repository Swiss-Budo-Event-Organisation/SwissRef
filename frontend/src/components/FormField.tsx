import { Children, cloneElement, isValidElement, ReactElement, ReactNode } from "react";
import { Col, Form } from "react-bootstrap";
import { useTranslation } from "react-i18next";
import DateField from "./DateField";
import DateTimeField from "./DateTimeField";
import MultiSelectDropdown from "./MultiSelectDropdown";
import SearchPicker from "./SearchPicker";

type FormFieldProps = {
    id: string;
    label: string;
    errors?: string[];
    required?: boolean;
    md?: number;
    help?: string;
    children: ReactNode;
};

type ControlProps = {
    "aria-describedby"?: string;
    "aria-required"?: boolean;
    "aria-invalid"?: boolean;
};

/**
 * Controls that take the ARIA props: those of react-bootstrap rendering a
 * native form element, and MultiSelectDropdown, which passes them to its toggle.
 */
const CONTROLS = new Set<unknown>([
    Form.Control,
    Form.Select,
    Form.Check,
    DateField,
    DateTimeField,
    MultiSelectDropdown,
    SearchPicker,
]);

/**
 * The field's control, given the ids of its help and errors, whether it is
 * required and whether it is invalid. Wrappers such as input groups pass the
 * attributes on to their first control.
 */
function describe(children: ReactNode, aria: ControlProps): ReactNode {
    if (!isValidElement(children)) return children;
    const element = children as ReactElement<ControlProps & { children?: ReactNode }>;
    if (CONTROLS.has(element.type)) {
        const own = element.props["aria-describedby"];
        return cloneElement(element, {
            ...aria,
            "aria-describedby": [own, aria["aria-describedby"]].filter(Boolean).join(" ") || undefined,
        });
    }
    // An input group or similar: describe its first control, keep the rest.
    // Other components without children stay as they are.
    if (element.props.children === undefined) return element;
    let done = false;
    const inner = Children.map(element.props.children, (child) => {
        if (done || !isValidElement(child) || !CONTROLS.has(child.type)) return child;
        done = true;
        return describe(child, aria);
    });
    return done ? cloneElement(element, {}, inner) : element;
}

/** The mark of a required field, for labels and legends; screen readers get aria-required instead. */
export function RequiredMark() {
    const { t } = useTranslation();
    return (
        <span className="text-danger" aria-hidden="true" title={t("form.required")}>
            {" "}
            *
        </span>
    );
}

/** Label, control, help and error messages of one form field. */
function FormField({ id, label, errors, required = false, md, help, children }: FormFieldProps) {
    const helpId = help ? `${id}-help` : undefined;
    const errorId = errors?.length ? `${id}-errors` : undefined;
    const control = describe(children, {
        "aria-describedby": [helpId, errorId].filter(Boolean).join(" ") || undefined,
        "aria-required": required || undefined,
        "aria-invalid": errorId ? true : undefined,
    });
    return (
        <Form.Group as={Col} md={md} className="mb-3" controlId={id}>
            <Form.Label>
                {label}
                {required && <RequiredMark />}
            </Form.Label>
            {control}
            {help && (
                <Form.Text id={helpId} muted>
                    {help}
                </Form.Text>
            )}
            {errorId && (
                // d-block: the control may be wrapped, e.g. in an input group.
                <div id={errorId}>
                    {errors?.map((message) => (
                        <Form.Control.Feedback key={message} type="invalid" className="d-block">
                            {message}
                        </Form.Control.Feedback>
                    ))}
                </div>
            )}
        </Form.Group>
    );
}

export default FormField;
