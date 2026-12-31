import { FormEvent, useRef, useState } from "react";
import { Button, Col, Form, Row } from "react-bootstrap";
import { useTranslation } from "react-i18next";
import { Link, useNavigate } from "react-router-dom";
import { toast } from "react-toastify";
import ErrorSummary from "../../../components/ErrorSummary";
import FormField from "../../../components/FormField";
import SubmitButton from "../../../components/SubmitButton";
import { useConfirm } from "../../../hooks/useConfirm";
import { useFocusOnError } from "../../../hooks/useFocusOnError";
import { useUnsavedChangesGuard } from "../../../hooks/useUnsavedChangesGuard";
import { FieldErrors, fieldErrors, flattenMessages, responseData } from "../../../lib/errors";
import { useDeleteItemMutation, useSaveItemMutation } from "../hooks/useShopQueries";
import { Category, Item, ItemData, ItemState, localized, VatRate } from "../utils/Shop";
import CategorySelect from "./CategorySelect";
import CycleProductFields from "./CycleProductFields";
import SizeFields, { SizeRow } from "./SizeFields";

const LANGUAGE_FIELDS = [
    { suffix: "", heading: "form.english", wrap: undefined },
    { suffix: "_de", heading: "form.german", wrap: "form.inGerman" },
    { suffix: "_fr", heading: "form.french", wrap: "form.inFrench" },
] as const;

const STATES: ItemState[] = ["available", "unavailable", "hidden"];

type CycleField = "cycle_product" | "cycle_product_de" | "cycle_product_fr";

type Values = Omit<ItemData, "category" | "vat_rate" | "variants" | "personalisation_max_length" | CycleField> &
    Record<CycleField, string> & {
        category: string;
        vat_rate: string;
        personalisation_max_length: string;
        variants: SizeRow[];
    };

type TextField = Extract<keyof Values, `${"name" | "description" | "info" | "personalisation_label"}${string}`>;

function initialValues(item: Item | undefined, vatRates: VatRate[]): Values {
    const vatRate = vatRates.find((rate) => rate.is_default) ?? vatRates[0];
    return {
        category: String(item?.category ?? ""),
        name: item?.name ?? "",
        name_de: item?.name_de ?? "",
        name_fr: item?.name_fr ?? "",
        description: item?.description ?? "",
        description_de: item?.description_de ?? "",
        description_fr: item?.description_fr ?? "",
        info: item?.info ?? "",
        info_de: item?.info_de ?? "",
        info_fr: item?.info_fr ?? "",
        price: item?.price ?? "",
        vat_rate: String(item?.vat_rate ?? vatRate?.id ?? ""),
        // Out of stock follows from the stock; saving it as available leaves it so.
        state: item?.state === "out_of_stock" ? "available" : (item?.state ?? "hidden"),
        personalised: item?.personalised ?? false,
        personalisation_label: item?.personalisation_label ?? "",
        personalisation_label_de: item?.personalisation_label_de ?? "",
        personalisation_label_fr: item?.personalisation_label_fr ?? "",
        personalisation_max_length: String(item?.personalisation_max_length ?? 30),
        made_to_order: item?.made_to_order ?? false,
        cycle_product: item?.cycle_product ?? "",
        cycle_product_de: item?.cycle_product_de ?? "",
        cycle_product_fr: item?.cycle_product_fr ?? "",
        // The variant without a size stands for "no sizes", which the form shows as no rows.
        variants: (item?.variants ?? []).filter((v) => v.size).map((variant, key) => ({ ...variant, key })),
    };
}

/** What is sent; fields the user left out are not sent as empty numbers. */
function toData(values: Values): ItemData {
    return {
        ...values,
        category: Number(values.category) || (null as unknown as number),
        vat_rate: Number(values.vat_rate),
        personalisation_max_length: Number(values.personalisation_max_length) || 30,
        made_to_order: values.personalised || values.made_to_order,
        cycle_product: values.cycle_product || null,
        cycle_product_de: values.cycle_product_de || null,
        cycle_product_fr: values.cycle_product_fr || null,
        variants: values.variants.map(({ id, size, active }) => ({ id, size: size.trim(), active })),
    };
}

type ItemFormProps = {
    /** The item to change; none for a new one. */
    item?: Item;
    categories: Category[];
    vatRates: VatRate[];
};

/** Creates an item of the shop, or changes or deletes one. */
function ItemForm({ item, categories, vatRates }: ItemFormProps) {
    const { t } = useTranslation(["shop", "common"]);
    const navigate = useNavigate();
    const save = useSaveItemMutation(item?.id);
    const remove = useDeleteItemMutation();
    const { confirm, dialog } = useConfirm();
    const [initial] = useState(() => initialValues(item, vatRates));
    const [values, setValues] = useState(initial);
    const [errors, setErrors] = useState<FieldErrors>({});
    const formRef = useRef<HTMLFormElement>(null);
    useFocusOnError(formRef, errors, Object.keys(errors).length > 0);
    const { allowLeaving } = useUnsavedChangesGuard(JSON.stringify(values) !== JSON.stringify(initial), confirm);
    const busy = save.isPending || remove.isPending;

    const set = <K extends keyof Values>(key: K, value: Values[K]) =>
        setValues((previous) => ({ ...previous, [key]: value }));

    async function handleSubmit(event: FormEvent<HTMLFormElement>) {
        event.preventDefault();
        setErrors({});
        try {
            await save.mutateAsync(toData(values));
            toast.success(item ? t("form.saved") : t("form.created"));
            allowLeaving();
            navigate("/shop/manage");
        } catch (error) {
            const found = fieldErrors(error);
            // The errors of the sizes may be given per row.
            const data = responseData(error) as { variants?: unknown } | undefined;
            if (data?.variants) {
                found.variants = flattenMessages(data.variants).filter((message) => message !== "[object Object]");
            }
            setErrors(found);
        }
    }

    async function handleDelete() {
        if (!item) return;
        const sure = await confirm({
            title: t("form.deleteTitle"),
            body: t("form.deleteBody", { name: localized(item, "name") }),
            confirmLabel: t("common:actions.delete"),
        });
        if (!sure) return;
        setErrors({});
        try {
            await remove.mutateAsync(item.id);
            toast.success(t("form.deleted"));
            allowLeaving();
            navigate("/shop/manage");
        } catch (error) {
            setErrors(fieldErrors(error));
        }
    }

    function text(field: TextField, label: string, options: { rows?: number; required?: boolean; help?: string }) {
        const { rows, required, help } = options;
        return (
            <FormField id={`item-${field}`} label={label} errors={errors[field]} required={required} help={help}>
                <Form.Control
                    {...(rows ? { as: "textarea", rows } : {})}
                    maxLength={rows ? undefined : 100}
                    value={values[field]}
                    onChange={(e) => set(field, e.target.value)}
                    isInvalid={Boolean(errors[field])}
                    disabled={busy}
                />
            </FormField>
        );
    }

    return (
        <Form ref={formRef} onSubmit={handleSubmit} noValidate>
            <ErrorSummary messages={errors.general} />
            <CycleProductFields
                values={values}
                errors={errors}
                disabled={busy}
                onChange={(changes) => setValues((previous) => ({ ...previous, ...changes }))}
            />
            <Row xs={1} lg={3}>
                {LANGUAGE_FIELDS.map(({ suffix, heading, wrap }) => {
                    const label = (field: string) => (wrap ? t(wrap, { field }) : field);
                    const required = suffix === "";
                    return (
                        <Col key={heading} as="fieldset">
                            <legend className="h5">{t(heading)}</legend>
                            {text(`name${suffix}`, label(t("form.name")), { required })}
                            {text(`description${suffix}`, label(t("form.description")), { rows: 4, required })}
                            {text(`info${suffix}`, label(t("form.info")), { rows: 2, help: t("form.infoHelp") })}
                            {values.personalised && text(`personalisation_label${suffix}`, label(t("form.label")), {})}
                        </Col>
                    );
                })}
            </Row>
            <fieldset>
                <legend className="h5">{t("form.details")}</legend>
                <Row xs={1} md={2}>
                    <FormField id="item-category" label={t("category")} errors={errors.category} required>
                        <CategorySelect
                            categories={categories}
                            none={t("common:select.choose")}
                            value={values.category}
                            onChange={(e) => set("category", e.target.value)}
                            isInvalid={Boolean(errors.category)}
                            disabled={busy}
                        />
                    </FormField>
                    <FormField id="item-state" label={t("form.state")} errors={errors.state}>
                        <Form.Select
                            value={values.state}
                            onChange={(e) => set("state", e.target.value as ItemState)}
                            disabled={busy}
                        >
                            {STATES.map((state) => (
                                <option key={state} value={state}>
                                    {t(`state.${state}`)}
                                </option>
                            ))}
                        </Form.Select>
                    </FormField>
                    <FormField
                        id="item-price"
                        label={t("form.price")}
                        errors={errors.price}
                        help={t("form.priceHelp")}
                        required
                    >
                        <Form.Control
                            type="number"
                            inputMode="decimal"
                            min={0}
                            step={0.01}
                            value={values.price}
                            onChange={(e) => set("price", e.target.value)}
                            isInvalid={Boolean(errors.price)}
                            disabled={busy}
                        />
                    </FormField>
                    <FormField id="item-vat" label={t("form.vatRate")} errors={errors.vat_rate}>
                        <Form.Select
                            value={values.vat_rate}
                            onChange={(e) => set("vat_rate", e.target.value)}
                            isInvalid={Boolean(errors.vat_rate)}
                            disabled={busy}
                        >
                            {vatRates.map((rate) => (
                                <option key={rate.id} value={rate.id}>
                                    {rate.name} ({Number(rate.rate)}%)
                                </option>
                            ))}
                        </Form.Select>
                    </FormField>
                </Row>
                <Form.Check
                    id="item-personalised"
                    className="mb-2"
                    label={t("form.personalised")}
                    checked={values.personalised}
                    onChange={(e) => set("personalised", e.target.checked)}
                    disabled={busy}
                />
                <Form.Check
                    id="item-made-to-order"
                    className="mb-3"
                    label={t("form.madeToOrder")}
                    checked={values.personalised || values.made_to_order}
                    onChange={(e) => set("made_to_order", e.target.checked)}
                    disabled={busy || values.personalised}
                />
                {values.personalised && (
                    <Row xs={1} md={2}>
                        <FormField
                            id="item-max-length"
                            label={t("form.maxLength")}
                            errors={errors.personalisation_max_length}
                        >
                            <Form.Control
                                type="number"
                                min={1}
                                max={100}
                                value={values.personalisation_max_length}
                                onChange={(e) => set("personalisation_max_length", e.target.value)}
                                isInvalid={Boolean(errors.personalisation_max_length)}
                                disabled={busy}
                            />
                        </FormField>
                    </Row>
                )}
            </fieldset>
            <SizeFields
                rows={values.variants}
                onChange={(rows) => set("variants", rows)}
                errors={errors.variants}
                disabled={busy}
            />
            <div className="d-flex flex-wrap gap-2">
                <Link to="/shop/manage" className="btn btn-secondary">
                    {t("common:actions.cancel")}
                </Link>
                <SubmitButton busy={save.isPending} busyLabel={t("common:saving")}>
                    {item ? t("common:actions.save") : t("form.create")}
                </SubmitButton>
                {item && (
                    <Button variant="outline-danger" className="ms-auto" onClick={handleDelete} disabled={busy}>
                        {t("form.delete")}
                    </Button>
                )}
            </div>
            {dialog}
        </Form>
    );
}

export default ItemForm;
