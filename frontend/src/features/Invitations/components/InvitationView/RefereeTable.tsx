import { useState } from "react";
import { Badge, Button, Form, Row, Table } from "react-bootstrap";
import { useTranslation } from "react-i18next";
import { extractDay, matchesSearch } from "../../../../lib/helper";
import { stay } from "../../../Events/utils/Accommodation";
import StatusBadge from "../../../../components/StatusBadge";
import {
    InvitationApplicationType,
    HeldLicense,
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
    /** The highest license of the referee, if they have one. */
    license?: HeldLicense;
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

type SortKey = "name" | "license";

/** Sort the rows by name, or by license with the highest first; those without a license come last. */
function sortRows(rows: Row[], key: SortKey | null, descending: boolean): Row[] {
    if (key === null) return rows;
    const byName = (a: Row, b: Row) => a.name.localeCompare(b.name);
    const compare = (a: Row, b: Row) => {
        if (key === "name") return byName(a, b);
        if (!a.license || !b.license) return a.license ? -1 : b.license ? 1 : 0;
        return a.license.level - b.license.level || a.license.name.localeCompare(b.license.name);
    };
    const sign = descending ? -1 : 1;
    return [...rows].sort((a, b) => {
        // Referees without a license stay last in both directions.
        if (key === "license" && (!a.license || !b.license)) return compare(a, b);
        return sign * compare(a, b) || byName(a, b);
    });
}

function RefereeTable({ rows: allRows, roles, observers, form, setForm, disabled, onRemove }: TableProps) {
    const { t } = useTranslation(["invitations", "common", "grades"]);
    const [term, setTerm] = useState("");
    const [sort, setSort] = useState<{ key: SortKey; descending: boolean } | null>(null);
    if (allRows.length === 0) {
        return <p className="text-body-secondary">{t("table.none")}</p>;
    }
    const rows = sortRows(
        allRows.filter((r) => matchesSearch(`${r.name} ${r.license?.name ?? ""}`, term)),
        sort?.key ?? null,
        sort?.descending ?? false,
    );

    function sortBy(key: SortKey) {
        setSort(sort?.key === key ? { key, descending: !sort.descending } : { key, descending: false });
    }
    const ariaSort = (key: SortKey) => (sort?.key === key ? (sort.descending ? "descending" : "ascending") : undefined);
    const sortButton = (key: SortKey, label: string) => (
        <Button variant="link" className="p-0 text-reset fw-bold text-decoration-none" onClick={() => sortBy(key)}>
            {label}
            {sort?.key === key && (
                <i className={`bi ms-1 bi-sort-${sort.descending ? "up" : "down"}`} aria-hidden="true" />
            )}
        </Button>
    );
    return (
        <>
            <Form.Control
                type="search"
                size="sm"
                className="mb-2"
                aria-label={t("table.filter")}
                placeholder={t("table.filter")}
                value={term}
                onChange={(e) => setTerm(e.target.value)}
            />
            <Table size="sm" hover responsive className="align-middle mb-3">
                <thead>
                    <tr>
                        <th>{t("table.invite")}</th>
                        <th aria-sort={ariaSort("name")}>{sortButton("name", t("table.referee"))}</th>
                        <th aria-sort={ariaSort("license")}>{sortButton("license", t("table.license"))}</th>
                        <th>{t("table.status")}</th>
                        <th>{t("table.role")}</th>
                        {/* Left out on phones, where the role needs the room. */}
                        <th className="text-end d-none d-sm-table-cell">{t("table.applied")}</th>
                    </tr>
                </thead>
                <tbody>
                    {rows.map(({ referee, name, license, application }) => {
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
                                <td>{license?.name ?? <span className="text-body-secondary">–</span>}</td>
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
            {rows.length === 0 && <p className="text-body-secondary">{t("table.noMatch")}</p>}
        </>
    );
}

export default RefereeTable;
