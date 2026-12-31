import { useState } from "react";
import { Button, Form, InputGroup, ListGroup, Row } from "react-bootstrap";
import { useTranslation } from "react-i18next";
import FormField from "../../../components/FormField";
import { FieldErrors } from "../../../lib/errors";
import { useCycleProductsQuery } from "../hooks/useShopQueries";
import { CycleProduct } from "../utils/CycleProducts";

const LANGUAGES = [
    { suffix: "", heading: "form.cycle.english" },
    { suffix: "_de", heading: "form.cycle.german" },
    { suffix: "_fr", heading: "form.cycle.french" },
] as const;

type Suffix = (typeof LANGUAGES)[number]["suffix"];

type Fields = Record<`${"cycle_product" | "name" | "description"}${Suffix}`, string> & { price: string };

type Props = {
    values: Fields;
    errors: FieldErrors;
    disabled: boolean;
    onChange: (changes: Partial<Fields>) => void;
};

/** Search for one product by name; the term starts as the name of the item. */
function ProductSearch({
    name,
    label,
    onChoose,
}: {
    name: string;
    label: string;
    onChoose: (p: CycleProduct) => void;
}) {
    const { t } = useTranslation("shop");
    const [typed, setTyped] = useState<string | null>(null);
    const [term, setTerm] = useState("");
    const found = useCycleProductsQuery(term);
    const query = typed ?? name;

    function search() {
        setTerm(query.trim());
    }

    return (
        <>
            <InputGroup className="mb-2">
                <Form.Control
                    type="search"
                    aria-label={t("form.cycle.term", { field: label })}
                    value={query}
                    onChange={(e) => setTyped(e.target.value)}
                    onKeyDown={(e) => {
                        // Enter would save the item.
                        if (e.key === "Enter") {
                            e.preventDefault();
                            search();
                        }
                    }}
                />
                <Button
                    variant="outline-secondary"
                    onClick={search}
                    disabled={!query.trim()}
                    aria-label={t("form.cycle.searchFor", { field: label })}
                >
                    {t("form.cycle.search")}
                </Button>
            </InputGroup>
            <div aria-live="polite">
                {term && found.isError && <p className="text-danger">{t("form.cycle.failed")}</p>}
                {term && found.data?.results.length === 0 && <p>{t("form.cycle.none")}</p>}
            </div>
            {term && Boolean(found.data?.results.length) && (
                <ListGroup className="mb-3">
                    {found.data?.results.map((product) => (
                        <ListGroup.Item
                            key={product.id}
                            action
                            type="button"
                            onClick={() => {
                                onChoose(product);
                                setTerm("");
                            }}
                        >
                            {product.name}
                        </ListGroup.Item>
                    ))}
                </ListGroup>
            )}
        </>
    );
}

/**
 * The product of Cycle Invoice for each language. Choosing one fills in what
 * is still empty of the item: name, description and, from the English one, the price.
 */
function CycleProductFields({ values, errors, disabled, onChange }: Props) {
    const { t } = useTranslation("shop");
    const connected = useCycleProductsQuery("").data?.connected === true;

    function choose(suffix: Suffix, product: CycleProduct) {
        const changes: Partial<Fields> = { [`cycle_product${suffix}`]: product.id };
        if (!values[`name${suffix}`]) changes[`name${suffix}`] = product.name;
        if (!values[`description${suffix}`]) changes[`description${suffix}`] = product.description ?? "";
        if (!suffix && !values.price && product.price) changes.price = product.price;
        onChange(changes);
    }

    return (
        <fieldset>
            <legend className="h5">{t("form.cycle.title")}</legend>
            <p>{t("form.cycle.help")}</p>
            <Row xs={1} lg={3}>
                {LANGUAGES.map(({ suffix, heading }) => {
                    const field = `cycle_product${suffix}` as const;
                    const label = t(heading);
                    return (
                        <div key={field}>
                            <FormField id={`item-${field}`} label={label} errors={errors[field]}>
                                <Form.Control
                                    value={values[field]}
                                    onChange={(e) => onChange({ [field]: e.target.value.trim() })}
                                    isInvalid={Boolean(errors[field])}
                                    disabled={disabled}
                                />
                            </FormField>
                            {connected && (
                                <ProductSearch
                                    name={values[`name${suffix}`] || values.name}
                                    label={label}
                                    onChoose={(product) => choose(suffix, product)}
                                />
                            )}
                        </div>
                    );
                })}
            </Row>
        </fieldset>
    );
}

export default CycleProductFields;
