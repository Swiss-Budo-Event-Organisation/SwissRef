import { useTranslation } from "react-i18next";
import StatusBadge from "../../../../components/StatusBadge";
import { formatDate, formatDateTime, formatTimeRange } from "../../../../lib/helper";
import { AppointmentType, InvitationConflictType } from "../../utils/Invitation";

/** When the appointment is: the times of one day, or from the start to the end. */
function when({ start, end }: AppointmentType): string {
    if (new Date(start).toDateString() === new Date(end).toDateString()) {
        return `${formatDate(start)}, ${formatTimeRange(start, end)}`;
    }
    return `${formatDateTime(start)} – ${formatDateTime(end)}`;
}

/** The invited referees with an overlapping appointment, each with those appointments. */
function ConflictList({ conflicts }: { conflicts: InvitationConflictType[] }) {
    const { t } = useTranslation("invitations");
    return (
        <>
            <p>{t("conflicts.intro", { count: conflicts.length })}</p>
            <ul className="list-unstyled mb-3">
                {conflicts.map((conflict) => (
                    <li key={conflict.referee} className="mb-2">
                        <span className="fw-bold">{conflict.name}</span>
                        <ul className="small mb-0">
                            {conflict.appointments.map((a) => (
                                <li key={a.competition}>
                                    {a.event_name} · {when(a)}{" "}
                                    <StatusBadge status={a.status} label={a.status_display} />
                                </li>
                            ))}
                        </ul>
                    </li>
                ))}
            </ul>
            <p className="mb-0">{t("conflicts.question")}</p>
        </>
    );
}

export default ConflictList;
