import DateField from "../../../components/DateField";
import { FormEvent, useMemo, useState } from "react";
import { Button, Col, Form, Row } from "react-bootstrap";
import { useTranslation } from "react-i18next";
import CollapsibleCard from "../../../components/CollapsibleCard";
import LoadingIndicator from "../../../components/LoadingIndicator";
import MultiSelectDropdown from "../../../components/MultiSelectDropdown";
import { useCategoriesQuery } from "../hooks/useEventFormQueries";
import { categoryOptions } from "../utils/EventForm";
import { isEmptyFilter, NO_FILTER, PastEventsFilterType } from "../utils/PastEvents";

type PastEventFilterFormProps = {
    /** Called with the filter, or with null once it is reset. */
    onFilter: (filter: PastEventsFilterType | null) => void;
    /** The filter applied, null without one. */
    active: PastEventsFilterType | null;
};

/** The advanced filter of the past events. Every field is optional; it is collapsed unless a filter is applied. */
function PastEventFilterForm({ onFilter, active }: PastEventFilterFormProps) {
    const { t } = useTranslation(["events", "user", "common"]);
    const [filter, setFilter] = useState<PastEventsFilterType>(active ?? NO_FILTER);
    const set = (changes: Partial<PastEventsFilterType>) => setFilter((current) => ({ ...current, ...changes }));
    const categoriesQuery = useCategoriesQuery();
    const categories = categoriesQuery.data;
    const options = useMemo(() => categoryOptions(categories ?? []), [categories]);

    function submit(e: FormEvent) {
        e.preventDefault();
        onFilter(isEmptyFilter(filter) ? null : filter);
    }

    function reset() {
        setFilter(NO_FILTER);
        onFilter(null);
    }

    return (
        <div className="mb-3">
            <CollapsibleCard title={t("filter.title")} defaultOpen={active !== null}>
                <Form onSubmit={submit} aria-label={t("filter.title")}>
                    <p className="small text-body-secondary">{t("filter.intro")}</p>
                    <Row className="g-2">
                        <Form.Group as={Col} sm={6} lg={3} controlId="past-start-after">
                            <Form.Label className="small mb-1">{t("user:historic.startAfter")}</Form.Label>
                            <DateField
                                onlyDays
                                value={filter.start_after}
                                max={filter.start_before || undefined}
                                onChange={(start_after) => set({ start_after })}
                            />
                        </Form.Group>
                        <Form.Group as={Col} sm={6} lg={3} controlId="past-start-before">
                            <Form.Label className="small mb-1">{t("user:historic.startBefore")}</Form.Label>
                            <DateField
                                onlyDays
                                value={filter.start_before}
                                min={filter.start_after || undefined}
                                onChange={(start_before) => set({ start_before })}
                            />
                        </Form.Group>
                        <Form.Group as={Col} sm={6} lg={3} controlId="past-location">
                            <Form.Label className="small mb-1">{t("user:historic.location")}</Form.Label>
                            <Form.Control
                                type="search"
                                value={filter.location}
                                placeholder={t("user:historic.locationPlaceholder")}
                                onChange={(e) => set({ location: e.target.value })}
                            />
                        </Form.Group>
                        <Form.Group as={Col} sm={6} lg={3}>
                            <Form.Label className="small mb-1" htmlFor={categories ? "past-category" : undefined}>
                                {t("filter.category")}
                            </Form.Label>
                            {categories ? (
                                <MultiSelectDropdown
                                    id="past-category"
                                    options={options}
                                    selected={filter.category}
                                    onChange={(category) => set({ category })}
                                    placeholder={t("filter.anyCategory")}
                                    searchPlaceholder={t("filter.searchCategory")}
                                />
                            ) : categoriesQuery.isError ? (
                                <div className="d-flex flex-wrap align-items-center gap-2 small">
                                    <span className="text-danger">{t("filter.categoriesFailed")}</span>
                                    <Button
                                        variant="outline-danger"
                                        size="sm"
                                        onClick={() => categoriesQuery.refetch()}
                                    >
                                        {t("common:actions.tryAgain")}
                                    </Button>
                                </div>
                            ) : (
                                <div>
                                    <LoadingIndicator center={false} size="sm" />
                                </div>
                            )}
                        </Form.Group>
                        <Col xs={12} className="d-flex justify-content-end gap-2">
                            {(active !== null || !isEmptyFilter(filter)) && (
                                <Button variant="outline-secondary" onClick={reset}>
                                    {t("user:historic.reset")}
                                </Button>
                            )}
                            <Button type="submit">
                                <i className="bi bi-funnel me-1" aria-hidden="true" /> {t("filter.apply")}
                            </Button>
                        </Col>
                    </Row>
                </Form>
            </CollapsibleCard>
        </div>
    );
}

export default PastEventFilterForm;
