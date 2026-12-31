import { FormEvent, useState } from "react";
import { Button, Form } from "react-bootstrap";
import { useTranslation } from "react-i18next";
import { Link } from "react-router-dom";
import { toast } from "react-toastify";
import FormField from "../../../components/FormField";
import { useUserName } from "../../../hooks/usePermissions";
import { addToBasket, MAX_QUANTITY } from "../utils/Basket";
import { activeVariants, Item, localized, Variant } from "../utils/Shop";

/** Chooses size, pieces and, for personalised items, the text, and puts them into the basket. */
function AddToBasket({ item, wait }: { item: Item; wait: (variant: Variant) => string | undefined }) {
    const { t } = useTranslation("shop");
    const variants = activeVariants(item);
    const sized = variants.some((variant) => variant.size);
    const name = useUserName();
    const [chosen, setChosen] = useState("");
    const [quantity, setQuantity] = useState("1");
    // The name of the user until they type something else.
    const [typed, setTyped] = useState<string>();
    const [tried, setTried] = useState(false);

    const variant = sized ? variants.find((entry) => String(entry.id) === chosen) : variants[0];
    const text = (typed ?? name).slice(0, item.personalisation_max_length);
    const pieces = Number(quantity);
    const errors = {
        size: tried && !variant ? [t("order.chooseSize")] : undefined,
        quantity:
            tried && !(Number.isInteger(pieces) && pieces >= 1 && pieces <= MAX_QUANTITY)
                ? [t("order.quantityRange", { max: MAX_QUANTITY })]
                : undefined,
        text: tried && item.personalised && !text.trim() ? [t("order.textNeeded")] : undefined,
    };

    function submit(event: FormEvent) {
        event.preventDefault();
        setTried(true);
        if (!variant?.id || !Number.isInteger(pieces) || pieces < 1 || pieces > MAX_QUANTITY) return;
        if (item.personalised && !text.trim()) return;
        addToBasket({
            variant: variant.id,
            quantity: pieces,
            personalisation: item.personalised ? text.trim() : "",
        });
        setTried(false);
        toast.success(t("order.added"));
    }

    return (
        <Form onSubmit={submit} noValidate className="col-md-6 col-lg-4">
            {sized && (
                <FormField id="order-size" label={t("order.size")} errors={errors.size} required>
                    <Form.Select value={chosen} onChange={(e) => setChosen(e.target.value)} isInvalid={!!errors.size}>
                        <option value="">{t("order.choose")}</option>
                        {variants.map((entry) => (
                            <option key={entry.id} value={entry.id}>
                                {wait(entry) ? `${entry.size} (${wait(entry)})` : entry.size}
                            </option>
                        ))}
                    </Form.Select>
                </FormField>
            )}
            {item.personalised && (
                <FormField
                    id="order-text"
                    label={localized(item, "personalisation_label") || t("personalisationText")}
                    errors={errors.text}
                    help={t("order.textHelp", { count: item.personalisation_max_length })}
                    required
                >
                    <Form.Control
                        value={text}
                        maxLength={item.personalisation_max_length}
                        onChange={(e) => setTyped(e.target.value)}
                        isInvalid={!!errors.text}
                    />
                </FormField>
            )}
            <FormField id="order-quantity" label={t("order.quantity")} errors={errors.quantity} required>
                <Form.Control
                    type="number"
                    inputMode="numeric"
                    min={1}
                    max={MAX_QUANTITY}
                    value={quantity}
                    onChange={(e) => setQuantity(e.target.value)}
                    isInvalid={!!errors.quantity}
                />
            </FormField>
            <div className="d-flex flex-wrap gap-2 mb-3">
                <Button type="submit">{t("order.add")}</Button>
                <Link to="/shop/basket" className="btn btn-outline-primary">
                    {t("order.toBasket")}
                </Link>
            </div>
        </Form>
    );
}

export default AddToBasket;
