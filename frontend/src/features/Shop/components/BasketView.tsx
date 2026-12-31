import { FormEvent, useRef, useState } from "react";
import { Alert, Button, Form, ListGroup } from "react-bootstrap";
import { useTranslation } from "react-i18next";
import { Link, useNavigate } from "react-router-dom";
import { toast } from "react-toastify";
import ErrorSummary from "../../../components/ErrorSummary";
import LoadError from "../../../components/LoadError";
import LoadingIndicator from "../../../components/LoadingIndicator";
import SubmitButton from "../../../components/SubmitButton";
import { useFocusOnError } from "../../../hooks/useFocusOnError";
import { FieldErrors, fieldErrors } from "../../../lib/errors";
import { useCollectionEventsQuery, useItemsQuery, usePlaceOrderMutation } from "../hooks/useShopQueries";
import { MAX_QUANTITY, saveBasket, useBasket } from "../utils/Basket";
import { formatPrice, localized, orderable } from "../utils/Shop";
import CollectionSelect from "./CollectionSelect";
import NoCollectionEvents from "./NoCollectionEvents";

/** What the user is about to order, and placing the order. */
function BasketView() {
    const { t } = useTranslation(["shop", "common"]);
    const items = useItemsQuery();
    const basket = useBasket();
    const place = usePlaceOrderMutation();
    const navigate = useNavigate();
    const [remark, setRemark] = useState("");
    const events = useCollectionEventsQuery();
    const [event, setEvent] = useState<number | null>(null);
    const [errors, setErrors] = useState<FieldErrors>({});
    const formRef = useRef<HTMLFormElement>(null);
    useFocusOnError(formRef, errors, Object.keys(errors).length > 0);

    if (items.isError) return <LoadError message={t("loadError")} onRetry={() => void items.refetch()} />;
    if (items.isPending) return <LoadingIndicator />;
    if (basket.lines.length === 0) {
        return (
            <>
                <Alert variant="secondary">{t("basket.empty")}</Alert>
                <Link to="/shop" className="btn btn-primary">
                    {t("basket.toShop")}
                </Link>
            </>
        );
    }

    // Each line with what the shop says about it now.
    const lines = basket.lines.map((line) => {
        const item = items.data.find((entry) => entry.variants.some((variant) => variant.id === line.variant));
        const variant = item?.variants.find((entry) => entry.id === line.variant);
        const name = item && `${localized(item, "name")}${variant?.size ? ` (${variant.size})` : ""}`;
        return { ...line, item, name, orderable: item !== undefined && orderable(item) && variant?.active === true };
    });
    const blocked = lines.some((line) => !line.orderable);
    const total = lines.reduce((sum, line) => sum + (line.orderable ? Number(line.item?.price) * line.quantity : 0), 0);

    const change = (at: number, quantity: number) =>
        saveBasket(basket.lines.map((line, index) => (index === at ? { ...line, quantity } : line)));

    async function submit(submitted: FormEvent) {
        submitted.preventDefault();
        setErrors({});
        try {
            await place.mutateAsync({
                key: basket.key,
                remark,
                event,
                lines: lines.map(({ variant, quantity, personalisation, item }) => ({
                    variant,
                    quantity,
                    personalisation,
                    price: item!.price,
                })),
            });
            saveBasket([]);
            toast.success(t("basket.placed"));
            void navigate("/shop/orders");
        } catch (error) {
            const found = fieldErrors(error);
            setErrors(found);
            // The prices or what can be had may have changed.
            void items.refetch();
            void events.refetch();
        }
    }

    return (
        <Form ref={formRef} onSubmit={submit} noValidate>
            <ErrorSummary messages={[...(errors.general ?? []), ...(errors.lines ?? []), ...(errors.event ?? [])]} />
            <ListGroup className="mb-3" aria-label={t("basket.title")}>
                {lines.map((line, at) => (
                    <ListGroup.Item key={at} className="d-flex flex-wrap align-items-center gap-2">
                        <span className="me-auto">
                            <span className="d-block fw-semibold">{line.name ?? t("basket.gone")}</span>
                            {line.personalisation && <span className="d-block small">“{line.personalisation}”</span>}
                            {line.orderable ? (
                                <span className="d-block small">{formatPrice(line.item!.price)}</span>
                            ) : (
                                <span className="d-block small text-danger">{t("basket.notAvailable")}</span>
                            )}
                        </span>
                        <Form.Control
                            type="number"
                            inputMode="numeric"
                            min={1}
                            max={MAX_QUANTITY}
                            className="w-auto"
                            aria-label={t("basket.quantity", { name: line.name ?? "" })}
                            value={line.quantity}
                            onChange={(e) => {
                                const quantity = Math.floor(Number(e.target.value));
                                if (quantity >= 1) change(at, Math.min(quantity, MAX_QUANTITY));
                            }}
                        />
                        <Button
                            variant="outline-danger"
                            aria-label={t("basket.remove", { name: line.name ?? "" })}
                            onClick={() => saveBasket(basket.lines.filter((_, index) => index !== at))}
                        >
                            <i className="bi bi-trash" aria-hidden="true" />
                        </Button>
                    </ListGroup.Item>
                ))}
            </ListGroup>
            <p className="fs-5">
                {t("order.total", { total: formatPrice(total.toFixed(2)) })}{" "}
                <span className="fs-6 text-body-secondary">{t("inclVat")}</span>
            </p>
            {events.data?.length === 0 && <NoCollectionEvents />}
            {events.data && events.data.length > 0 && (
                <div className="mb-3 col-md-8 col-lg-6">
                    <CollectionSelect
                        id="order-event"
                        events={events.data}
                        current={(() => {
                            const chosen = events.data.find((entry) => entry.id === event);
                            return chosen ? { ...chosen, available: true } : null;
                        })()}
                        onChange={setEvent}
                    />
                    <Form.Text muted>{t("collection.later")}</Form.Text>
                </div>
            )}
            <Form.Group controlId="order-remark" className="mb-3 col-md-8 col-lg-6">
                <Form.Label>{t("basket.remark")}</Form.Label>
                <Form.Control
                    as="textarea"
                    maxLength={500}
                    value={remark}
                    onChange={(e) => setRemark(e.target.value)}
                />
            </Form.Group>
            {blocked && <Alert variant="warning">{t("basket.blocked")}</Alert>}
            <SubmitButton busy={place.isPending} busyLabel={t("common:saving")} disabled={blocked}>
                {t("basket.place")}
            </SubmitButton>
        </Form>
    );
}

export default BasketView;
