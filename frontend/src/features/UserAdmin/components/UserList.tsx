import { ReactNode, useMemo, useState } from "react";
import { Alert, Button, Dropdown, Form, InputGroup, Table } from "react-bootstrap";
import { useTranslation } from "react-i18next";
import LoadingIndicator from "../../../components/LoadingIndicator";
import { toast } from "react-toastify";
import { useConfirm } from "../../../hooks/useConfirm";
import { errorMessages } from "../../../lib/errors";
import { useSetActiveMutation, useUserProfilesQuery } from "../hooks/useUserAdminQueries";
import DeleteUserModal from "./DeleteUserModal";
import EditUserModal from "./EditUserModal";
import { formatAddress, formatBirthday, searchUsers, UserProfileType } from "../utils/Users";

/** A piece of information, or a dash if the user does not share it. */
function Shared({ children }: { children: ReactNode }) {
    const { t } = useTranslation(["users", "common"]);
    if (children) return <>{children}</>;
    return (
        <>
            <span className="text-body-secondary" aria-hidden="true">
                –
            </span>
            <span className="visually-hidden">{t("list.notShared")}</span>
        </>
    );
}

function PhoneLink({ label, icon, number }: { label: string; icon: string; number: string }) {
    return (
        <span className="text-nowrap">
            <i className={`bi ${icon} me-1`} aria-hidden="true" />
            <span className="visually-hidden">{label}: </span>
            <a href={`tel:${number.replace(/\s+/g, "")}`}>{number}</a>
        </span>
    );
}

/**
 * Deactivates the user after asking, or reactivates them at once: deactivated
 * users cannot log in and are not offered for invitations.
 */
function useActiveToggle(user: UserProfileType) {
    const { t } = useTranslation(["users", "common"]);
    const { confirm, dialog } = useConfirm();
    const mutation = useSetActiveMutation(user.id, {
        onSuccess: (data) =>
            toast.success(t(data.is_active ? "active.reactivated" : "active.deactivated", { name: user.name })),
        onError: (error) => toast.error(errorMessages(error, t("active.failed")).join(" ")),
    });

    async function toggle() {
        if (user.is_active) {
            const ok = await confirm({
                title: t("active.deactivateTitle", { name: user.name }),
                body: t("active.deactivateBody", { name: user.name }),
                confirmLabel: t("active.deactivate"),
                variant: "primary",
            });
            if (!ok) return;
        }
        mutation.mutate(!user.is_active);
    }

    return { toggle, pending: mutation.isPending, dialog };
}

/**
 * The actions on the user that the logged-in user may use: edit, deactivate
 * and delete. Buttons on large screens; on smaller ones, where the table has
 * no room for them, folded into one menu.
 */
function UserActions({ user }: { user: UserProfileType }) {
    const { t } = useTranslation(["users", "common"]);
    const [editing, setEditing] = useState(false);
    const [deleting, setDeleting] = useState(false);
    const active = useActiveToggle(user);
    const activeIcon = `bi ${user.is_active ? "bi-person-slash" : "bi-person-check"} me-1`;
    const activeLabel = t(user.is_active ? "active.deactivate" : "active.reactivate");
    return (
        <>
            <div className="d-none d-lg-flex justify-content-end gap-2">
                {user.can_change && (
                    <Button
                        size="sm"
                        variant="outline-primary"
                        onClick={() => setEditing(true)}
                        aria-label={t("edit.title", { name: user.name })}
                    >
                        <i className="bi bi-pencil me-1" aria-hidden="true" /> {t("common:actions.edit")}
                    </Button>
                )}
                {user.can_set_active && (
                    <Button
                        size="sm"
                        variant="outline-secondary"
                        onClick={active.toggle}
                        disabled={active.pending}
                        aria-label={t(user.is_active ? "active.deactivateName" : "active.reactivateName", {
                            name: user.name,
                        })}
                    >
                        <i className={activeIcon} aria-hidden="true" /> {activeLabel}
                    </Button>
                )}
                {user.can_delete && (
                    <Button
                        size="sm"
                        variant="outline-danger"
                        onClick={() => setDeleting(true)}
                        aria-label={t("list.deleteName", { name: user.name })}
                    >
                        <i className="bi bi-trash me-1" aria-hidden="true" /> {t("common:actions.delete")}
                    </Button>
                )}
            </div>
            <Dropdown align="end" className="d-lg-none text-end">
                <Dropdown.Toggle
                    size="sm"
                    variant="outline-primary"
                    aria-label={t("list.actionsName", { name: user.name })}
                >
                    <i className="bi bi-three-dots-vertical" aria-hidden="true" />
                </Dropdown.Toggle>
                <Dropdown.Menu className="shadow" popperConfig={{ strategy: "fixed" }}>
                    {user.can_change && (
                        <Dropdown.Item as="button" onClick={() => setEditing(true)}>
                            <i className="bi bi-pencil me-2" aria-hidden="true" />
                            {t("common:actions.edit")}
                        </Dropdown.Item>
                    )}
                    {user.can_set_active && (
                        <Dropdown.Item as="button" onClick={active.toggle} disabled={active.pending}>
                            <i className={activeIcon.replace("me-1", "me-2")} aria-hidden="true" />
                            {activeLabel}
                        </Dropdown.Item>
                    )}
                    {user.can_delete && (
                        <Dropdown.Item as="button" className="text-danger" onClick={() => setDeleting(true)}>
                            <i className="bi bi-trash me-2" aria-hidden="true" />
                            {t("common:actions.delete")}
                        </Dropdown.Item>
                    )}
                </Dropdown.Menu>
            </Dropdown>
            {user.can_change && <EditUserModal user={user} show={editing} onHide={() => setEditing(false)} />}
            {user.can_delete && <DeleteUserModal user={user} show={deleting} onHide={() => setDeleting(false)} />}
            {active.dialog}
        </>
    );
}

function Contact({ user }: { user: UserProfileType }) {
    const { t } = useTranslation(["users", "common"]);
    const shared = Boolean(user.email || user.phone || user.mobile);
    return (
        <Shared>
            {shared && (
                <div className="d-flex flex-column">
                    {user.email && (
                        <a href={`mailto:${user.email}`} className="text-break">
                            {user.email}
                        </a>
                    )}
                    {user.phone && <PhoneLink label={t("list.phone")} icon="bi-telephone" number={user.phone} />}
                    {user.mobile && <PhoneLink label={t("list.mobile")} icon="bi-phone" number={user.mobile} />}
                </div>
            )}
        </Shared>
    );
}

/** The cells hidden on smaller screens, where the details button shows them instead. */
const WIDE = "d-none d-lg-table-cell";

function UserRow({ user, actions }: { user: UserProfileType; actions: boolean }) {
    const { t } = useTranslation(["users", "common"]);
    const [expanded, setExpanded] = useState(false);
    const detailsId = `user-details-${user.id}`;
    return (
        <>
            <tr>
                <th scope="row" className="fw-normal">
                    <div className="fw-semibold">
                        {user.name}
                        {!user.is_active && (
                            <span className="badge text-bg-secondary ms-2 fw-normal">
                                <i className="bi bi-pause-circle me-1" aria-hidden="true" />
                                {t("list.inactive")}
                            </span>
                        )}
                    </div>
                    {user.name !== user.username && <div className="small text-body-secondary">{user.username}</div>}
                    <Button
                        variant="link"
                        size="sm"
                        className="d-lg-none p-0"
                        onClick={() => setExpanded((e) => !e)}
                        aria-expanded={expanded}
                        aria-controls={expanded ? detailsId : undefined}
                        aria-label={t("list.detailsName", { name: user.name })}
                    >
                        <i className={`bi ${expanded ? "bi-chevron-up" : "bi-chevron-down"} me-1`} aria-hidden="true" />
                        {t("list.details")}
                    </Button>
                </th>
                <td>
                    {user.highest_license ? (
                        <span className="badge text-bg-secondary">{user.highest_license.name}</span>
                    ) : (
                        <span className="text-body-secondary">{t("list.noLicense")}</span>
                    )}
                </td>
                <td className={WIDE}>
                    <Contact user={user} />
                </td>
                <td className={`${WIDE} text-nowrap`}>
                    <Shared>{user.dob && formatBirthday(user.dob)}</Shared>
                </td>
                <td className={WIDE}>
                    <Shared>{user.address && formatAddress(user.address)}</Shared>
                </td>
                {actions && (
                    <td className="text-nowrap">
                        <UserActions user={user} />
                    </td>
                )}
            </tr>
            {expanded && (
                <tr id={detailsId} className="d-lg-none">
                    <td colSpan={actions ? 6 : 5}>
                        <dl className="mb-0">
                            <dt>{t("list.contact")}</dt>
                            <dd>
                                <Contact user={user} />
                            </dd>
                            <dt>{t("common:fields.dob")}</dt>
                            <dd>
                                <Shared>{user.dob && formatBirthday(user.dob)}</Shared>
                            </dd>
                            <dt>{t("common:fields.address")}</dt>
                            <dd className="mb-0">
                                <Shared>{user.address && formatAddress(user.address)}</Shared>
                            </dd>
                        </dl>
                    </td>
                </tr>
            )}
        </>
    );
}

/**
 * All active users with their highest license and whatever else they
 * share, searched in the browser. Staff members also see the deactivated
 * users, marked inactive.
 */
function UserList() {
    const { t } = useTranslation(["users", "common"]);
    const query = useUserProfilesQuery();
    const [search, setSearch] = useState("");
    const users = useMemo(() => searchUsers(query.data ?? [], search), [query.data, search]);
    const total = query.data?.length ?? 0;
    // The actions column is only there if the logged-in user may manage anyone.
    const actions = useMemo(
        () => (query.data ?? []).some((u) => u.can_change || u.can_delete || u.can_set_active),
        [query.data],
    );

    let content: ReactNode;
    if (query.isPending) {
        content = <LoadingIndicator />;
    } else if (query.isError) {
        content = (
            <Alert variant="danger" className="d-flex flex-wrap align-items-center gap-2">
                <span className="me-auto">{t("list.loadFailed")}</span>
                <Button variant="outline-danger" size="sm" onClick={() => query.refetch()}>
                    {t("common:actions.tryAgain")}
                </Button>
            </Alert>
        );
    } else if (users.length === 0) {
        content = (
            <p className="text-body-secondary" role="status">
                {search.trim() ? t("list.noMatch") : t("list.none")}
            </p>
        );
    } else {
        content = (
            <Table responsive hover className="align-middle">
                <caption className="visually-hidden">{t("common:titles.users")}</caption>
                <thead>
                    <tr>
                        <th scope="col">{t("list.name")}</th>
                        <th scope="col">{t("list.license")}</th>
                        <th scope="col" className={WIDE}>
                            {t("list.contact")}
                        </th>
                        <th scope="col" className={WIDE}>
                            {t("common:fields.dob")}
                        </th>
                        <th scope="col" className={WIDE}>
                            {t("common:fields.address")}
                        </th>
                        {actions && (
                            <th scope="col">
                                <span className="visually-hidden">{t("common:actions.actions")}</span>
                            </th>
                        )}
                    </tr>
                </thead>
                <tbody>
                    {users.map((user) => (
                        <UserRow key={user.id} user={user} actions={actions} />
                    ))}
                </tbody>
            </Table>
        );
    }

    return (
        <>
            <p className="text-body-secondary">{t("list.intro")}</p>
            <Form onSubmit={(e) => e.preventDefault()} role="search" className="mb-3">
                <InputGroup>
                    <InputGroup.Text>
                        <i className="bi bi-search" aria-hidden="true" />
                    </InputGroup.Text>
                    <Form.Control
                        type="search"
                        placeholder={t("list.searchPlaceholder")}
                        aria-label={t("list.searchLabel")}
                        value={search}
                        onChange={(e) => setSearch(e.target.value.trimStart())}
                    />
                    {search && (
                        <Button variant="outline-secondary" onClick={() => setSearch("")}>
                            {t("common:actions.clear")}
                        </Button>
                    )}
                </InputGroup>
            </Form>
            {query.isSuccess && search.trim() && users.length > 0 && (
                <p className="small text-body-secondary" role="status">
                    {t("list.found", { found: users.length, count: total })}
                </p>
            )}
            {content}
        </>
    );
}

export default UserList;
