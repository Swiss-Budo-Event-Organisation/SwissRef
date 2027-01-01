import { Alert, Table } from "react-bootstrap";
import { useTranslation } from "react-i18next";
import BackButton from "../../../components/BackButton";
import { extractDay } from "../../../lib/helper";
import { ReadOnlyAttendanceType } from "../utils/Grades";

/** Who attended the competition, for the viewers of a category. */
function AttendanceReadOnly({ data }: { data: ReadOnlyAttendanceType }) {
    const { t } = useTranslation(["grades", "invitations"]);
    const { competition, referees } = data;
    return (
        <div className="mb-5">
            <BackButton fallback={`/events/${competition.event}`} />
            <h1 className="mb-1">{t("page.title")}</h1>
            <p className="mb-3">
                {competition.event_name}, {extractDay(competition.start)}
            </p>
            <Alert variant="info">{t("readOnly.note")}</Alert>
            {referees.length === 0 ? (
                <p role="status">{t("readOnly.none")}</p>
            ) : (
                <Table size="sm" responsive className="align-middle">
                    <thead>
                        <tr>
                            <th>{t("invitations:table.referee")}</th>
                            <th>{t("invitations:table.role")}</th>
                            <th>{t("page.title")}</th>
                        </tr>
                    </thead>
                    <tbody>
                        {referees.map((row) => (
                            <tr key={row.application}>
                                <td>{row.name}</td>
                                <td>{row.role_display}</td>
                                <td>
                                    {row.attendance ? t(`attendance.${row.attendance}`) : t("readOnly.notRecorded")}
                                </td>
                            </tr>
                        ))}
                    </tbody>
                </Table>
            )}
        </div>
    );
}

export default AttendanceReadOnly;
