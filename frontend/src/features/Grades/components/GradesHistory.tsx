import { ReactNode, useState } from "react";
import { Button, Card, CardText, Col, Form, Row } from "react-bootstrap";
import { useTranslation } from "react-i18next";
import LoadError from "../../../components/LoadError";
import LoadingIndicator from "../../../components/LoadingIndicator";
import { useLicenseQuery } from "../../../hooks/useQueries";
import { useExaminationQuery } from "../../Profile/hooks/useUserQueries";
import { useOwnFeedbackQuery, useOwnGradesQuery } from "../hooks/useGradeQueries";
import {
    filterExams,
    filterGradeEntries,
    gradeEntries,
    HistoryFilter,
    HistoryKind,
    historyYears,
    isFiltered,
    NO_HISTORY_FILTER,
} from "../utils/History";
import ExaminationItem from "./ExaminationItem";
import OwnGradeItem from "./OwnGradeItem";

type SectionProps = {
    id: string;
    title: string;
    query: { isError: boolean; data: unknown; refetch: () => unknown };
    loadFailed: string;
    /** Shown without any entry at all. */
    none: string;
    /** Shown when the filter leaves none of the entries. */
    count: number;
    total: number;
    children: ReactNode;
};

/** A card of the history, with its loading, error, empty and filtered states. */
function HistorySection({ id, title, query, loadFailed, none, count, total, children }: SectionProps) {
    const { t } = useTranslation(["grades", "common"]);
    return (
        <Card as="section" className="shadow-sm mb-4" aria-labelledby={id}>
            <Card.Header className="d-flex justify-content-between align-items-center">
                <h2 id={id} className="h6 mb-0 fw-bold">
                    {title}
                </h2>
                {query.data != null && total > 0 && (
                    <span className="small">{t("history.count", { count, total })}</span>
                )}
            </Card.Header>
            <Card.Body>
                {query.isError && query.data == null ? (
                    <div className="d-flex flex-wrap align-items-center gap-2">
                        <CardText className="text-danger mb-0 me-auto">{loadFailed}</CardText>
                        <Button variant="outline-danger" size="sm" onClick={() => query.refetch()}>
                            {t("common:actions.tryAgain")}
                        </Button>
                    </div>
                ) : query.data == null ? (
                    <LoadingIndicator center={false} />
                ) : total === 0 ? (
                    <CardText className="text-body-secondary">{none}</CardText>
                ) : count === 0 ? (
                    <CardText className="text-body-secondary">{t("history.noMatches")}</CardText>
                ) : (
                    children
                )}
            </Card.Body>
        </Card>
    );
}

/**
 * The user's examinations and grades, the latter with the contest feedback of
 * their events, to search and filter: by a text, by the kind and by the year.
 * Everything is loaded at once and filtered here, as one referee's history
 * stays short.
 */
function GradesHistory({ user }: { user: number }) {
    const { t } = useTranslation(["grades", "user", "feedback", "common"]);
    const [filter, setFilter] = useState<HistoryFilter>(NO_HISTORY_FILTER);
    const exams = useExaminationQuery(user);
    const grades = useOwnGradesQuery();
    const feedback = useOwnFeedbackQuery();
    const licenses = useLicenseQuery();
    const set = (changes: Partial<HistoryFilter>) => setFilter((current) => ({ ...current, ...changes }));

    const allExams = exams.data ?? [];
    // Together, so that no event shows up without its grade or its feedback for a moment.
    const loaded = grades.data != null && !feedback.isPending;
    const allEntries = loaded ? gradeEntries(grades.data ?? [], feedback.data ?? []) : [];
    const shownExams = filterExams(allExams, filter, licenses.data);
    const shownEntries = filterGradeEntries(allEntries, filter);
    const years = historyYears(allExams, allEntries);
    // A year from before the data changed stays selectable.
    if (filter.year && !years.includes(filter.year)) years.unshift(filter.year);

    return (
        <>
            <Form role="search" aria-label={t("history.filter")} className="mb-4" onSubmit={(e) => e.preventDefault()}>
                <Row className="g-2 align-items-end">
                    <Form.Group as={Col} md={6} controlId="history-search">
                        <Form.Label className="small mb-1">{t("history.search")}</Form.Label>
                        <Form.Control
                            type="search"
                            value={filter.search}
                            placeholder={t("history.searchPlaceholder")}
                            onChange={(e) => set({ search: e.target.value })}
                        />
                    </Form.Group>
                    <Form.Group as={Col} sm={6} md={3} controlId="history-kind">
                        <Form.Label className="small mb-1">{t("history.kind")}</Form.Label>
                        <Form.Select value={filter.kind} onChange={(e) => set({ kind: e.target.value as HistoryKind })}>
                            <option value="all">{t("history.kinds.all")}</option>
                            <option value="exams">{t("history.kinds.exams")}</option>
                            <option value="grades">{t("history.kinds.grades")}</option>
                        </Form.Select>
                    </Form.Group>
                    <Form.Group as={Col} sm={6} md={3} controlId="history-year">
                        <Form.Label className="small mb-1">{t("history.year")}</Form.Label>
                        <Form.Select value={filter.year} onChange={(e) => set({ year: e.target.value })}>
                            <option value="">{t("history.anyYear")}</option>
                            {years.map((year) => (
                                <option key={year} value={year}>
                                    {year}
                                </option>
                            ))}
                        </Form.Select>
                    </Form.Group>
                </Row>
                {isFiltered(filter) && (
                    <Button variant="link" size="sm" className="px-0 mt-1" onClick={() => setFilter(NO_HISTORY_FILTER)}>
                        {t("history.reset")}
                    </Button>
                )}
            </Form>
            {filter.kind !== "grades" && (
                <HistorySection
                    id="history-exams"
                    title={t("user:exams.title")}
                    query={exams}
                    loadFailed={t("user:exams.loadFailed")}
                    none={t("user:exams.none")}
                    count={shownExams.length}
                    total={allExams.length}
                >
                    {shownExams.map((exam) => (
                        <ExaminationItem exam={exam} key={exam.id} />
                    ))}
                </HistorySection>
            )}
            {filter.kind !== "exams" && feedback.isError && feedback.data == null && (
                <LoadError className="mb-4" message={t("feedback:listFailed")} onRetry={() => feedback.refetch()} />
            )}
            {filter.kind !== "exams" && (
                <HistorySection
                    id="history-grades"
                    title={t("common:titles.grades")}
                    query={{
                        isError: grades.isError,
                        data: loaded ? allEntries : undefined,
                        refetch: grades.refetch,
                    }}
                    loadFailed={t("own.loadFailed")}
                    none={t("own.none")}
                    count={shownEntries.length}
                    total={allEntries.length}
                >
                    <ul className="list-unstyled mb-0">
                        {shownEntries.map((entry) => (
                            <OwnGradeItem key={entry.key} entry={entry} />
                        ))}
                    </ul>
                </HistorySection>
            )}
        </>
    );
}

export default GradesHistory;
