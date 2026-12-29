import { Button, Form, InputGroup } from "react-bootstrap";
import { useTranslation } from "react-i18next";

type SearchInputProps = {
    value: string;
    onChange: (value: string) => void;
    /** What is searched; read by screen readers. */
    label: string;
    placeholder: string;
    className?: string;
};

/** A search field with its magnifier and, once filled in, a button to clear it. */
function SearchInput({ value, onChange, label, placeholder, className }: SearchInputProps) {
    const { t } = useTranslation();
    return (
        <InputGroup className={className}>
            <InputGroup.Text>
                <i className="bi bi-search" aria-hidden="true" />
            </InputGroup.Text>
            <Form.Control
                type="search"
                placeholder={placeholder}
                aria-label={label}
                value={value}
                onChange={(e) => onChange(e.target.value)}
            />
            {value && (
                <Button variant="outline-secondary" onClick={() => onChange("")}>
                    {t("actions.clear")}
                </Button>
            )}
        </InputGroup>
    );
}

export default SearchInput;
