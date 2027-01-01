import { useMemo } from "react";
import { Col, Form, Nav, Row } from "react-bootstrap";
import { useTranslation } from "react-i18next";
import { Link, useSearchParams } from "react-router-dom";
import LoadError from "../../../components/LoadError";
import LoadingIndicator from "../../../components/LoadingIndicator";
import MultiSelectDropdown from "../../../components/MultiSelectDropdown";
import { useHasPermission, VIEW_DETAILED_RANKING, VIEW_RANKING } from "../../../hooks/usePermissions";
import { errorMessages } from "../../../lib/errors";
import { useCategoriesQuery } from "../../Events/hooks/useEventFormQueries";
import { categoryOptions } from "../../Events/utils/EventForm";
import { useRankingQuery } from "../hooks/useRankingQuery";
import { filterFromParams, filterParams, Period, PERIODS, RankingFilter } from "../utils/Ranking";
import RankingTable from "./RankingTable";

/**
 * The ranking of the referees by their grades, or with `details` also the
 * grade of each event. The filter is kept in the address, so it stays when
 * switching between the two and in a bookmark.
 */
function Ranking({ details = false }: { details?: boolean }) {
    const { t } = useTranslation(["ranking", "common"]);
    const [params, setParams] = useSearchParams();
    const filter = useMemo(() => filterFromParams(params), [params]);
    const canViewRanking = useHasPermission(VIEW_RANKING) === true;
    const canViewDetails = useHasPermission(VIEW_DETAILED_RANKING) === true;
    const canViewBoth = canViewRanking && canViewDetails;
    const categories = useCategoriesQuery();
    const options = useMemo(() => categoryOptions(categories.data ?? []), [categories.data]);
    const query = useRankingQuery(filter, details);
    const set = (changes: Partial<RankingFilter>) =>
        setParams(filterParams({ ...filter, ...changes }), { replace: true });
    const search = filterParams(filter).toString();

    let content;
    if (query.isPending) {
        content = <LoadingIndicator />;
    } else if (query.isError) {
        content = (
            <LoadError
                message={errorMessages(query.error, t("loadFailed")).join(" ")}
                onRetry={() => query.refetch()}
            />
        );
    } else if (query.data.referees.length === 0) {
        content = (
            <p className="text-body-secondary" role="status">
                {t("empty")}
            </p>
        );
    } else {
        content = (
            <>
                <p className="small text-body-secondary" role="status">
                    {t("found", { count: query.data.referees.length })}
                </p>
                <RankingTable referees={query.data.referees} events={details ? query.data.events : undefined} />
            </>
        );
    }

    return (
        <>
            {canViewBoth && (
                <Nav variant="tabs" className="mb-3" aria-label={t("views.label")}>
                    {[
                        { path: "/ranking", label: t("views.ranking"), active: !details },
                        { path: "/ranking/events", label: t("views.events"), active: details },
                    ].map((view) => (
                        <Nav.Item key={view.path}>
                            <Nav.Link
                                as={Link}
                                to={{ pathname: view.path, search }}
                                active={view.active}
                                aria-current={view.active ? "page" : undefined}
                            >
                                {view.label}
                            </Nav.Link>
                        </Nav.Item>
                    ))}
                </Nav>
            )}
            <Form onSubmit={(e) => e.preventDefault()} role="search" aria-label={t("filter.title")} className="mb-3">
                <Row className="g-2">
                    <Form.Group as={Col} md={4} lg={3} controlId="ranking-period">
                        <Form.Label className="small mb-1">{t("filter.period")}</Form.Label>
                        <Form.Select value={filter.period} onChange={(e) => set({ period: e.target.value as Period })}>
                            {PERIODS.map((period) => (
                                <option key={period} value={period}>
                                    {t(`periods.${period}`)}
                                </option>
                            ))}
                        </Form.Select>
                    </Form.Group>
                    <Col md={8} lg={5}>
                        <label className="form-label small mb-1" htmlFor="ranking-category">
                            {t("filter.categories")}
                        </label>
                        <MultiSelectDropdown
                            id="ranking-category"
                            options={options}
                            selected={filter.categories}
                            onChange={(selected) => set({ categories: selected })}
                            placeholder={t("filter.allCategories")}
                        />
                    </Col>
                </Row>
            </Form>
            {content}
        </>
    );
}

export default Ranking;
