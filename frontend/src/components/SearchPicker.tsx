import { KeyboardEvent, useContext, useState } from "react";
import { Button, Form, InputGroup, Spinner } from "react-bootstrap";
import FormContext from "react-bootstrap/FormContext";
import { useTranslation } from "react-i18next";

export type SearchPickerOption = {
    value: number;
    label: string;
};

/** The fewest characters that are searched for. */
export const MIN_SEARCH_LENGTH = 3;

type SearchPickerProps = {
    /** The options found for the query; the search itself is up to the caller. */
    options: SearchPickerOption[];
    /** The chosen option, or null while none is chosen. */
    value: SearchPickerOption | null;
    onChange: (value: SearchPickerOption | null) => void;
    /** Called with what was typed; it is at least `MIN_SEARCH_LENGTH` long once the caller should search. */
    onQueryChange: (query: string) => void;
    loading?: boolean;
    placeholder?: string;
    disabled?: boolean;
    "aria-describedby"?: string;
    "aria-required"?: boolean;
    "aria-invalid"?: boolean;
};

/**
 * A search field that chooses one option from what the server finds for the
 * typed text. Nothing is searched before `MIN_SEARCH_LENGTH` characters
 * were typed. The field is a combobox that controls a listbox: the arrow
 * keys move through the options, Enter chooses the active one and Escape
 * closes the list. It takes the id of the surrounding form group.
 */
function SearchPicker({
    options,
    value,
    onChange,
    onQueryChange,
    loading = false,
    placeholder,
    disabled = false,
    ...aria
}: SearchPickerProps) {
    const { t } = useTranslation();
    const [query, setQuery] = useState("");
    const [typing, setTyping] = useState(false);
    const [active, setActive] = useState(0);
    const id = useContext(FormContext).controlId;

    const searching = typing && query.trim().length >= MIN_SEARCH_LENGTH;
    const listId = `${id}-options`;
    const optionId = (v: number) => `${id}-option-${v}`;
    const activeOption = options[Math.min(active, options.length - 1)];
    const showList = searching && !loading && options.length > 0;

    function update(next: string) {
        setQuery(next);
        setTyping(true);
        setActive(0);
        onQueryChange(next.trim().length >= MIN_SEARCH_LENGTH ? next.trim() : "");
    }

    function stop() {
        setTyping(false);
        setQuery("");
        onQueryChange("");
    }

    function choose(option: SearchPickerOption) {
        onChange(option);
        stop();
    }

    function handleKey(e: KeyboardEvent<HTMLInputElement>) {
        if (e.key === "ArrowDown" || e.key === "ArrowUp") {
            if (!showList) return;
            e.preventDefault();
            const step = e.key === "ArrowDown" ? 1 : -1;
            setActive((Math.min(active, options.length - 1) + step + options.length) % options.length);
        } else if (e.key === "Enter") {
            // Enter would submit the surrounding form.
            if (typing) e.preventDefault();
            if (showList && activeOption) choose(activeOption);
        } else if (e.key === "Escape" && typing) {
            e.preventDefault();
            stop();
        }
    }

    return (
        <div className="position-relative">
            <InputGroup>
                <Form.Control
                    type="search"
                    role="combobox"
                    autoComplete="off"
                    aria-expanded={showList}
                    aria-controls={showList ? listId : undefined}
                    aria-autocomplete="list"
                    aria-activedescendant={showList && activeOption ? optionId(activeOption.value) : undefined}
                    placeholder={placeholder ?? t("select.searchMin", { count: MIN_SEARCH_LENGTH })}
                    value={typing ? query : (value?.label ?? "")}
                    onChange={(e) => update(e.target.value)}
                    onKeyDown={handleKey}
                    onBlur={stop}
                    disabled={disabled}
                    {...aria}
                />
                {value && !typing && (
                    <Button
                        variant="outline-secondary"
                        onClick={() => onChange(null)}
                        disabled={disabled}
                        aria-label={t("select.clear")}
                    >
                        <i className="bi bi-x-lg" aria-hidden="true" />
                    </Button>
                )}
            </InputGroup>
            <div aria-live="polite" className="form-text">
                {typing && !searching && t("select.searchMin", { count: MIN_SEARCH_LENGTH })}
                {searching && loading && (
                    <Spinner animation="border" size="sm" role="status" aria-label={t("loading")} />
                )}
                {searching && !loading && options.length === 0 && t("select.noMatches")}
            </div>
            {showList && (
                <div
                    id={listId}
                    role="listbox"
                    aria-label={t("select.results")}
                    className="dropdown-menu show w-100 shadow choice-menu"
                >
                    {options.map((option) => (
                        // The options are chosen with the keys of the search field, which keeps the focus.
                        // eslint-disable-next-line jsx-a11y-x/click-events-have-key-events
                        <div
                            key={option.value}
                            id={optionId(option.value)}
                            role="option"
                            aria-selected={option.value === value?.value}
                            tabIndex={-1}
                            className={`dropdown-item${option === activeOption ? " choice-active" : ""}`}
                            onMouseDown={(e) => e.preventDefault()}
                            onMouseEnter={() => setActive(options.indexOf(option))}
                            onClick={() => choose(option)}
                        >
                            {option.label}
                        </div>
                    ))}
                </div>
            )}
        </div>
    );
}

export default SearchPicker;
