import DateField from "../../../components/DateField";
import { FormEvent, useState } from "react";
import { Button, Col, Form, Row } from "react-bootstrap";
import { useTranslation } from "react-i18next";
import CollapsibleCard from "../../../components/CollapsibleCard";
import MultiSelectDropdown from "../../../components/MultiSelectDropdown";
import { applicationStatuses } from "../../Events/utils/Application";
import { HistoricSearchType, isEmptySearch, NO_HISTORIC_SEARCH } from "../utils/User";

type HistoricSearchFormProps = {
    /** Called with the criteria, or with null once they are reset. */
    onSearch: (criteria: HistoricSearchType | null) => void;
    /** The criteria searched for, null without a search. */
    active: HistoricSearchType | null;
};

/**
 * The search of all the user's applications on the server, to find old
 * ones that have not been loaded. Every field is optional. It is collapsed
 * unless a search is shown.
 */
function HistoricSearchForm({ onSearch, active }: HistoricSearchFormProps) {
    const { t } = useTranslation("user");
    const [criteria, setCriteria] = useState<HistoricSearchType>(active ?? NO_HISTORIC_SEARCH);
    const set = (changes: Partial<HistoricSearchType>) => setCriteria((current) => ({ ...current, ...changes }));

    function submit(e: FormEvent) {
        e.preventDefault();
        onSearch(isEmptySearch(criteria) ? null : criteria);
    }

    function reset() {
        setCriteria(NO_HISTORIC_SEARCH);
        onSearch(null);
    }

    return (
        <div className="mb-3">
            <CollapsibleCard title={t("historic.title")} defaultOpen={active !== null}>
                <Form onSubmit={submit} aria-label={t("historic.title")}>
                    <p className="small text-body-secondary">{t("historic.intro")}</p>
                    <Row className="g-2">
                        <Form.Group as={Col} sm={6} lg={3} controlId="historic-start-after">
                            <Form.Label className="small mb-1">{t("historic.startAfter")}</Form.Label>
                            <DateField
                                onlyDays
                                value={criteria.start_after}
                                max={criteria.start_before || undefined}
                                onChange={(start_after) => set({ start_after })}
                            />
                        </Form.Group>
                        <Form.Group as={Col} sm={6} lg={3} controlId="historic-start-before">
                            <Form.Label className="small mb-1">{t("historic.startBefore")}</Form.Label>
                            <DateField
                                onlyDays
                                value={criteria.start_before}
                                min={criteria.start_after || undefined}
                                onChange={(start_before) => set({ start_before })}
                            />
                        </Form.Group>
                        <Form.Group as={Col} sm={6} lg={3} controlId="historic-location">
                            <Form.Label className="small mb-1">{t("historic.location")}</Form.Label>
                            <Form.Control
                                type="search"
                                value={criteria.location}
                                placeholder={t("historic.locationPlaceholder")}
                                onChange={(e) => set({ location: e.target.value })}
                            />
                        </Form.Group>
                        <Form.Group as={Col} sm={6} lg={3}>
                            <Form.Label className="small mb-1" htmlFor="historic-status">
                                {t("historic.status")}
                            </Form.Label>
                            <MultiSelectDropdown
                                id="historic-status"
                                options={applicationStatuses()}
                                selected={criteria.status}
                                onChange={(status) => set({ status })}
                                placeholder={t("historic.anyStatus")}
                                searchPlaceholder={t("historic.searchStatus")}
                            />
                        </Form.Group>
                        <Form.Group as={Col} lg={9} controlId="historic-text">
                            <Form.Label className="small mb-1">{t("historic.text")}</Form.Label>
                            <Form.Control
                                type="search"
                                value={criteria.search}
                                placeholder={t("historic.textPlaceholder")}
                                onChange={(e) => set({ search: e.target.value })}
                            />
                        </Form.Group>
                        <Col lg={3} className="d-flex align-items-end gap-2">
                            {(active !== null || !isEmptySearch(criteria)) && (
                                <Button variant="outline-secondary" onClick={reset}>
                                    {t("historic.reset")}
                                </Button>
                            )}
                            <Button type="submit" className="flex-grow-1">
                                <i className="bi bi-search me-1" aria-hidden="true" /> {t("historic.search")}
                            </Button>
                        </Col>
                    </Row>
                </Form>
            </CollapsibleCard>
        </div>
    );
}

export default HistoricSearchForm;
