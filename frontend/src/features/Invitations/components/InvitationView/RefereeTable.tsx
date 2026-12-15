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
    setTravelGroup,
    toggleReferee,
    travelGroupOf,
} from "../../utils/Invitation";

/** A row of the referee table: an application, or a referee added without one. */
export type Row = {
    referee: number;
    name: string;
    /** The highest license of the referee, if they have one. */
    license?: HeldLicense;
    /** Postal code and city of the referee, if they have an address. */
    place?: string;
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

type SortKey = "invite" | "name" | "license" | "status" | "role" | "travelGroup" | "place" | "applied";

/**
 * Sort the rows by a column, ascending or descending, then by name. Referees
 * without a value (no license, no address, not invited, not applied) stay
 * last in both directions.
 */
function sortRows(
    rows: Row[],
    key: SortKey | null,
    descending: boolean,
    form: InvitationForm,
    roles: RoleOption[],
): Row[] {
    if (key === null) return rows;
    const byName = (a: Row, b: Row) => a.name.localeCompare(b.name);
    const roleLabel = (r: Row) => roles.find((o) => o.value === roleOf(form, r.referee))?.label;
    const value = (r: Row): string | number | undefined => {
        switch (key) {
            case "invite":
                return isInvited(form, r.referee) ? 0 : 1;
            case "name":
                return r.name;
            case "license":
                return r.license ? r.license.level : undefined;
            case "status":
                return r.application?.status_display;
            case "role":
                return roleLabel(r);
            case "travelGroup":
                return travelGroupOf(form, r.referee) ?? undefined;
            case "place":
                return r.place || undefined;
            case "applied":
                return r.application?.created;
        }
    };
    const compare = (a: string | number, b: string | number) =>
        typeof a === "number" && typeof b === "number" ? a - b : String(a).localeCompare(String(b));
    const sign = descending ? -1 : 1;
    return [...rows].sort((a, b) => {
        const x = value(a);
        const y = value(b);
        if (x === undefined || y === undefined) {
            if (x === undefined && y === undefined) return byName(a, b);
            return x === undefined ? 1 : -1;
        }
        return sign * compare(x, y) || byName(a, b);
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
        allRows.filter((r) => matchesSearch(`${r.name} ${r.license?.name ?? ""} ${r.place ?? ""}`, term)),
        sort?.key ?? null,
        sort?.descending ?? false,
        form,
        roles,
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
            <Table size="sm" hover responsive className="align-middle mb-3 table-cards">
                <thead>
                    <tr>
                        <th aria-sort={ariaSort("invite")}>{sortButton("invite", t("table.invite"))}</th>
                        <th aria-sort={ariaSort("name")}>{sortButton("name", t("table.referee"))}</th>
                        <th aria-sort={ariaSort("license")}>{sortButton("license", t("table.license"))}</th>
                        <th aria-sort={ariaSort("status")}>{sortButton("status", t("table.status"))}</th>
                        <th aria-sort={ariaSort("role")}>{sortButton("role", t("table.role"))}</th>
                        {form.travelGroups > 0 && (
                            <th aria-sort={ariaSort("travelGroup")}>
                                {sortButton("travelGroup", t("table.travelGroup"))}
                            </th>
                        )}
                        {/* Left out on phones, where the role needs the room. */}
                        <th aria-sort={ariaSort("place")} className="d-none d-md-table-cell">
                            {sortButton("place", t("table.place"))}
                        </th>
                        {/* Left out on phones, where the role needs the room. */}
                        <th className="text-end d-none d-sm-table-cell" aria-sort={ariaSort("applied")}>
                            {sortButton("applied", t("table.applied"))}
                        </th>
                    </tr>
                </thead>
                <tbody>
                    {rows.map(({ referee, name, license, place, application }) => {
                        const selected = isInvited(form, referee);
                        const role = roleOf(form, referee);
                        const account = application?.account ?? "active";
                        // Inactive and deleted referees may be taken out, but not invited anew.
                        const selectable = (application?.selectable ?? true) && (account === "active" || selected);
                        return (
                            <tr key={referee} className={selectable ? undefined : "text-body-secondary"}>
                                <td data-label={t("table.invite")}>
                                    <Form.Check
                                        id={`invite-${referee}`}
                                        aria-label={t("table.inviteName", { name })}
                                        checked={selected}
                                        disabled={disabled || !selectable}
                                        onChange={() => setForm(toggleReferee(form, referee))}
                                    />
                                </td>
                                <td className="text-break" data-label={t("table.referee")}>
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
                                <td data-label={t("table.license")}>
                                    {license?.name ?? <span className="text-body-secondary">–</span>}
                                </td>
                                <td data-label={t("table.status")}>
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
                                <td data-label={t("table.role")}>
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
                                {form.travelGroups > 0 && (
                                    <td data-label={t("table.travelGroup")}>
                                        {selected ? (
                                            <Form.Select
                                                size="sm"
                                                aria-label={t("table.travelGroupOf", { name })}
                                                value={travelGroupOf(form, referee) ?? ""}
                                                disabled={disabled || !selectable}
                                                onChange={(e) =>
                                                    setForm(
                                                        setTravelGroup(
                                                            form,
                                                            referee,
                                                            e.target.value ? Number(e.target.value) : null,
                                                        ),
                                                    )
                                                }
                                            >
                                                <option value="">–</option>
                                                {Array.from({ length: form.travelGroups }, (_, i) => (
                                                    <option key={i + 1} value={i + 1}>
                                                        {`G${i + 1}`}
                                                    </option>
                                                ))}
                                            </Form.Select>
                                        ) : (
                                            <span className="text-body-secondary">–</span>
                                        )}
                                    </td>
                                )}
                                <td className="d-none d-md-table-cell" data-label={t("table.place")}>
                                    {place ?? <span className="text-body-secondary">–</span>}
                                </td>
                                <td
                                    className="text-end text-body-secondary d-none d-sm-table-cell"
                                    data-label={t("table.applied")}
                                >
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
