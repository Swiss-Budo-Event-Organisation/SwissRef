import { Badge, Button, Form, Row, Table } from "react-bootstrap";
import { useTranslation } from "react-i18next";
import { extractDay } from "../../../../lib/helper";
import { stay } from "../../../Events/utils/Accommodation";
import StatusBadge from "../../../../components/StatusBadge";
import {
    InvitationApplicationType,
    InvitationForm,
    isInvited,
    Role,
    RoleOption,
    roleOf,
    rolesFor,
    setRole,
    toggleReferee,
} from "../../utils/Invitation";

/** A row of the referee table: an application, or a referee added without one. */
export type Row = {
    referee: number;
    name: string;
    application?: InvitationApplicationType;
};

type TableProps = {
    rows: Row[];
    roles: RoleOption[];
    /** The referees who can be observers. */
    observers: ReadonlySet<number>;
    form: InvitationForm;
    setForm: (form: InvitationForm) => void;
    disabled: boolean;
    onRemove: (referee: number) => void;
};

function RefereeTable({ rows, roles, observers, form, setForm, disabled, onRemove }: TableProps) {
    const { t } = useTranslation(["invitations", "common", "grades"]);
    if (rows.length === 0) {
        return <p className="text-body-secondary">{t("table.none")}</p>;
    }
    return (
        <Table size="sm" hover responsive className="align-middle mb-3">
            <thead>
                <tr>
                    <th>{t("table.invite")}</th>
                    <th>{t("table.referee")}</th>
                    <th>{t("table.status")}</th>
                    <th>{t("table.role")}</th>
                    {/* Left out on phones, where the role needs the room. */}
                    <th className="text-end d-none d-sm-table-cell">{t("table.applied")}</th>
                </tr>
            </thead>
            <tbody>
                {rows.map(({ referee, name, application }) => {
                    const selected = isInvited(form, referee);
                    const role = roleOf(form, referee);
                    const account = application?.account ?? "active";
                    // Inactive and deleted referees may be taken out, but not invited anew.
                    const selectable = (application?.selectable ?? true) && (account === "active" || selected);
                    return (
                        <tr key={referee} className={selectable ? undefined : "text-body-secondary"}>
                            <td>
                                <Form.Check
                                    id={`invite-${referee}`}
                                    aria-label={t("table.inviteName", { name })}
                                    checked={selected}
                                    disabled={disabled || !selectable}
                                    onChange={() => setForm(toggleReferee(form, referee))}
                                />
                            </td>
                            <td className="text-break">
                                <label htmlFor={`invite-${referee}`} className="mb-0">
                                    {name}
                                </label>
                                {account !== "active" && (
                                    <Badge bg="secondary" className="ms-2 fw-normal">
                                        <i
                                            className={`bi ${account === "deleted" ? "bi-person-x" : "bi-pause-circle"}`}
                                            aria-hidden="true"
                                        />{" "}
                                        {t(account === "deleted" ? "table.deleted" : "table.inactive")}
                                    </Badge>
                                )}
                                {application && !application.has_email && (
                                    <Badge
                                        bg="warning"
                                        text="dark"
                                        className="ms-2 fw-normal"
                                        title={t("table.noEmailTitle")}
                                    >
                                        <i className="bi bi-exclamation-triangle" aria-hidden="true" />{" "}
                                        {t("table.noEmail")}
                                    </Badge>
                                )}
                                {application?.accommodation_request && (
                                    <div className="small text-body-secondary">
                                        <i className="bi bi-house-door" aria-hidden="true" />{" "}
                                        <span className="visually-hidden">{t("table.accommodation")}: </span>
                                        {application.accommodation_request.accommodation_name
                                            ? [
                                                  application.accommodation_request.accommodation_name,
                                                  stay(application.accommodation_request),
                                                  application.accommodation_request.remark,
                                              ]
                                                  .filter(Boolean)
                                                  .join(" · ")
                                            : t("table.noAccommodation")}
                                    </div>
                                )}
                            </td>
                            <td>
                                {application ? (
                                    <StatusBadge status={application.status} label={application.status_display} />
                                ) : (
                                    <>
                                        <Badge bg="body-tertiary" className="border text-body fw-normal">
                                            {t("table.notApplied")}
                                        </Badge>
                                        <Button
                                            variant="link"
                                            size="sm"
                                            className="px-2 py-1 ms-1 lh-1 text-body-secondary"
                                            aria-label={t("table.remove", { name })}
                                            onClick={() => onRemove(referee)}
                                            disabled={disabled}
                                        >
                                            <i className="bi bi-x-lg" aria-hidden="true" />
                                        </Button>
                                    </>
                                )}
                            </td>
                            <td>
                                {selected ? (
                                    <Form.Select
                                        size="sm"
                                        className="table-select-wide"
                                        aria-label={t("table.roleOf", { name })}
                                        value={role ?? "referee"}
                                        disabled={disabled || !selectable}
                                        onChange={(e) => setForm(setRole(form, referee, e.target.value as Role))}
                                    >
                                        {rolesFor(roles, observers, referee, role).map((r) => (
                                            <option key={r.value} value={r.value}>
                                                {r.label}
                                            </option>
                                        ))}
                                    </Form.Select>
                                ) : (
                                    <span className="text-body-secondary">–</span>
                                )}
                            </td>
                            <td className="text-end text-body-secondary d-none d-sm-table-cell">
                                {application ? extractDay(application.created) : "–"}
                            </td>
                        </tr>
                    );
                })}
            </tbody>
        </Table>
    );
}

export default RefereeTable;
