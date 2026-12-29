import { ReactNode, useMemo, useState } from "react";
import { useTranslation } from "react-i18next";
import { Link } from "react-router-dom";
import { Alert, Button, Card, CardBody, CardHeader, CardText, CardTitle, Nav } from "react-bootstrap";
import { ApplicationType, CompetitionOverviewType } from "../../../lib/types";
import { extractDay, extractTime, formattedDateRange } from "../../../lib/helper";
import LoadingIndicator from "../../../components/LoadingIndicator";
import { errorMessages } from "../../../lib/errors";
import { LocationAddress } from "../../../components/Location";
import StatusBadge from "../../../components/StatusBadge";
import WithdrawButton from "../../Events/components/WithdrawButton";
import { applicationStatusClass, applicationStatusInfo } from "../../Events/utils/Application";
import { useApplicationQuery } from "../hooks/useUserQueries";
import { APPLICATION_TABS, ApplicationTab, filterApplications, tabTitle } from "../utils/Applications";
import { HistoricSearchType } from "../utils/User";
import HistoricSearchForm from "./HistoricSearchForm";
import InvitationModal from "./InvitationModal";
import ShowGrade from "../../Grades/components/ShowGrade";
import { useOwnGradesQuery } from "../../Grades/hooks/useGradeQueries";
import { GradeType } from "../../Grades/utils/Grades";
import LoadError from "../../../components/LoadError";
import SearchInput from "../../../components/SearchInput";

function Browse() {
    const { t } = useTranslation(["user", "common"]);
    return (
        <Link to="/events" className="text-nowrap">
            {t("applications.browse")}
        </Link>
    );
}

/** Where to go next from a tab without applications. */
const EMPTY_NEXT: Record<ApplicationTab, ReactNode> = {
    upcoming: <Browse />,
    invited: <Browse />,
    past: null,
    all: <Browse />,
};

function ApplicationsList({ user }: { user: number }) {
    const { t } = useTranslation(["user", "common"]);
    const applicationQuery = useApplicationQuery(user);
    const [tab, setTab] = useState<ApplicationTab>("upcoming");
    const [search, setSearch] = useState("");
    // Searched on the server, in the All tab only.
    const [historic, setHistoric] = useState<HistoricSearchType | null>(null);
    const historicQuery = useApplicationQuery(user, historic);
    const searching = tab === "all" && historic !== null;
    const source = searching ? historicQuery : applicationQuery;
    // The loaded applications are filtered here, without asking the server again.
    const pages = source.data?.pages;
    const loaded = useMemo(() => pages?.flatMap((page) => page.results) ?? [], [pages]);
    const shown = useMemo(() => filterApplications(loaded, tab, search), [loaded, tab, search]);
    // The own grades by event; an application shows the grade of its event.
    const gradesQuery = useOwnGradesQuery();
    const gradeOf = useMemo(
        () => new Map((gradesQuery.data ?? []).filter((g) => g.event !== null).map((g) => [g.event!, g])),
        [gradesQuery.data],
    );
    if (applicationQuery.data == null) {
        // Also while the query waits to start, so the page never stays empty.
        if (!applicationQuery.isError) return <LoadingIndicator />;
        return <LoadError message={t("applications.loadFailed")} onRetry={() => applicationQuery.refetch()} />;
    }
    const term = search.trim();
    const total = pages?.[0]?.count ?? 0;
    return (
        <>
            <SearchInput
                className="mb-3"
                value={search}
                onChange={setSearch}
                label={t("applications.searchLabel")}
                placeholder={t("applications.searchPlaceholder")}
            />
            <Nav
                variant="tabs"
                activeKey={tab}
                onSelect={(key) => key && setTab(key as ApplicationTab)}
                // One row of tabs that scrolls sideways on small screens.
                className="mb-3 flex-nowrap overflow-x-auto overflow-y-hidden text-nowrap pt-1 px-1"
                aria-label={t("applications.tabsLabel")}
                role="tablist"
            >
                {APPLICATION_TABS.map((key) => (
                    <Nav.Item key={key} role="presentation">
                        {/* The tabs filter one list, shown in the panel below. */}
                        <Nav.Link eventKey={key} id={`applications-tab-${key}`} aria-controls="applications-panel">
                            {tabTitle(key)}
                        </Nav.Link>
                    </Nav.Item>
                ))}
            </Nav>
            <div role="tabpanel" id="applications-panel" aria-labelledby={`applications-tab-${tab}`}>
                {tab === "all" && <HistoricSearchForm onSearch={setHistoric} active={historic} />}
                {searching && historicQuery.isLoading && <LoadingIndicator />}
                {searching && historicQuery.isError && (
                    <Alert variant="danger">
                        {errorMessages(historicQuery.error, t("user:applications.searchFailed")).join(" ")}
                    </Alert>
                )}
                {searching && historicQuery.isSuccess && (
                    <p className="small text-body-secondary" role="status">
                        {total === 0
                            ? t("applications.historicNone")
                            : t("applications.historicFound", { count: total })}
                    </p>
                )}
                {source.isSuccess &&
                    (shown.length === 0 ? (
                        searching && total === 0 ? null : (
                            <p className="text-body-secondary" role="status">
                                {term ? (
                                    t("applications.noMatch", { term })
                                ) : (
                                    <>
                                        <span>{t(`applications.empty.${tab}`)}</span>
                                        {EMPTY_NEXT[tab] && <> {EMPTY_NEXT[tab]}</>}
                                    </>
                                )}
                            </p>
                        )
                    ) : (
                        shown.map((elem) => (
                            <Application
                                key={elem.id}
                                app={elem}
                                grade={gradeOf.get(elem.competition_overview?.event.id ?? -1)}
                            />
                        ))
                    ))}
                {source.hasNextPage && (
                    <div className="d-flex flex-column align-items-center gap-1 mt-3">
                        <span className="small text-body-secondary">
                            {t("applications.loaded", { loaded: loaded.length, count: total })}
                        </span>
                        <Button
                            variant="outline-primary"
                            onClick={() => source.fetchNextPage()}
                            disabled={source.isFetchingNextPage}
                        >
                            {source.isFetchingNextPage ? t("common:loading") : t("applications.loadOlder")}
                        </Button>
                    </div>
                )}
            </div>
        </>
    );
}

function Application({ app, grade }: { app: ApplicationType; grade?: GradeType }) {
    const competition: CompetitionOverviewType | undefined = app.competition_overview;
    if (competition == null) return <></>;
    const description = applicationStatusInfo(app.status);
    return (
        <>
            <Card className={`${applicationStatusClass(app.status)} mb-3`}>
                <CardHeader className="d-flex flex-wrap justify-content-between align-items-center column-gap-3 row-gap-1">
                    <CardTitle as="h2" className="h6 mb-0">
                        {competition.event.name} &ndash; {formattedDateRange(competition.start)} &ndash;{" "}
                        {extractTime(competition.start)}
                    </CardTitle>
                    <StatusBadge status={app.status} />
                </CardHeader>
                {/* The button sits next to the text if there is room, else below it, on the right. */}
                <CardBody className="d-flex flex-wrap align-items-center column-gap-3 row-gap-2">
                    <div className="me-auto">
                        <CardText className="mb-1">
                            {
                                <LocationAddress location={competition.event.location}>
                                    &nbsp;&ndash;&nbsp;
                                </LocationAddress>
                            }
                        </CardText>
                        {competition.info && <CardText className="mb-1">{competition.info}</CardText>}
                        {description && <CardText className="small mb-0">{description}</CardText>}
                    </div>
                    {(app.has_invitation || grade || app.can_cancel) && (
                        <div className="ms-auto d-flex flex-wrap gap-2">
                            {grade && <ShowGrade grade={grade} title={competition.event.name} />}
                            {app.has_invitation && <ShowInvitation application={app.id} />}
                            {app.can_cancel && (
                                <WithdrawButton application={app.id} day={extractDay(competition.start)} />
                            )}
                        </div>
                    )}
                </CardBody>
            </Card>
        </>
    );
}

/** A button opening the invitation the user received. */
function ShowInvitation({ application }: { application: number }) {
    const { t } = useTranslation(["user", "common"]);
    const [show, setShow] = useState(false);
    return (
        <>
            <Button variant="outline-primary" onClick={() => setShow(true)}>
                <i className="bi bi-eye me-1" aria-hidden="true" /> {t("applications.showInvitation")}
            </Button>
            <InvitationModal application={application} show={show} onHide={() => setShow(false)} />
        </>
    );
}

export default ApplicationsList;
