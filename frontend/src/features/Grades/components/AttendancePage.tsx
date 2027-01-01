import BackButton from "../../../components/BackButton";
import { useRecordTitle } from "../../../layouts/usePageTitle";
import { ReactNode } from "react";
import { useTranslation } from "react-i18next";
import { Link, Navigate } from "react-router-dom";
import { extractDay } from "../../../lib/helper";
import QueryStatus from "../../../components/QueryStatus";
import { useAttendanceQuery } from "../hooks/useGradeQueries";
import { Step, STEPS, stepPath } from "../utils/Attendance";
import { AttendanceOverviewType } from "../utils/Grades";
import AttendanceReadOnly from "./AttendanceReadOnly";

function Steps({ competition, current, grades }: { competition: number; current: Step; grades: boolean }) {
    const { t } = useTranslation("grades");
    return (
        <nav aria-label={t("page.steps")} className="mb-3">
            <ol className="nav nav-pills gap-2 ps-0">
                {STEPS.filter(({ step }) => grades || step !== "grades").map(({ step, label }, index) => (
                    <li key={step} className="nav-item">
                        <Link
                            to={stepPath(competition, step)}
                            className={`nav-link${step === current ? " active" : ""}`}
                            aria-current={step === current ? "step" : undefined}
                        >
                            {index + 1}. {label}
                        </Link>
                    </li>
                ))}
            </ol>
        </nav>
    );
}

type Props = {
    pk: number;
    step: Step;
    children: (data: AttendanceOverviewType) => ReactNode;
};

/**
 * A step of confirming the attendance at a competition, for the admins and
 * head referees of the event and staff members: loads the referees and
 * shows the steps. Observers only get the grades step, and viewers of the
 * categories only read who attended.
 */
function AttendancePage({ pk, step, children }: Props) {
    const { t } = useTranslation("grades");
    const query = useAttendanceQuery(pk);
    useRecordTitle(query.data?.competition.event_name);
    return (
        <QueryStatus
            query={query}
            title={t("page.title")}
            loadError={t("page.loadFailed")}
            forbidden={t("page.forbidden")}
        >
            {(data) =>
                "read_only" in data ? (
                    <AttendanceReadOnly data={data} />
                ) : (
                    <>
                        <BackButton fallback={`/events/${data.competition.event}`} />
                        <h1 className="mb-1">{t("page.title")}</h1>
                        <p className="mb-3">
                            {data.competition.event_name}, {extractDay(data.competition.start)}
                        </p>
                        {data.can_confirm_attendance && (
                            <Steps competition={data.competition.id} current={step} grades={data.can_enter_grades} />
                        )}
                        {/* Observers only enter grades. */}
                        {step === "grades" && !data.can_enter_grades ? (
                            // Not allowed to grade: back to the attendance, or the event for those who can't confirm it either.
                            <Navigate
                                to={
                                    data.can_confirm_attendance
                                        ? stepPath(data.competition.id, "attendance")
                                        : `/events/${data.competition.event}`
                                }
                                replace
                            />
                        ) : data.can_confirm_attendance || step === "grades" ? (
                            children(data)
                        ) : (
                            <Navigate to={stepPath(data.competition.id, "grades")} replace />
                        )}
                    </>
                )
            }
        </QueryStatus>
    );
}

export default AttendancePage;
