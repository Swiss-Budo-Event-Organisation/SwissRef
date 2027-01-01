import { ReactNode, useContext } from "react";
import { Container, Nav, Navbar, NavDropdown } from "react-bootstrap";
import { useTranslation } from "react-i18next";
import { Link, useLocation } from "react-router-dom";
import { BrandMark } from "./BrandMark";
import LanguageSwitcher from "./LanguageSwitcher";
import ThemeToggle from "./ThemeToggle";
import { UserContext } from "../layouts/UserContext";
import { useProfileQuery } from "../features/Profile/hooks/useUserQueries";
import {
    useCanManageTasks,
    useCanViewErrors,
    useCanViewPendingAccounts,
    useHasPermission,
    VIEW_DETAILED_RANKING,
    VIEW_RANKING,
    CHANGE_ITEMS,
    VIEW_ITEMS,
    VIEW_STOCK,
    ORDER_ITEMS,
    VIEW_ORDERS,
    PROCESS_ORDERS,
    VIEW_INVOICES,
} from "../hooks/usePermissions";
import { useProfileLanguage } from "../features/Profile/hooks/useProfileLanguage";
import { useProfileTheme } from "../features/Profile/hooks/useProfileTheme";
import { ADD_USERS } from "../features/UserAdmin/utils/Users";
import { useAssignmentOptionsQuery } from "../features/Assignment/hooks/useAssignmentQueries";
import { useMailOptionsQuery } from "../features/Mail/hooks/useMailQueries";
import { useGradeOptionsQuery } from "../features/Grades/hooks/useGradeQueries";
import { useExaminationOptionsQuery } from "../features/Examinations/hooks/useExaminationQueries";
import { usePendingAccountsQuery } from "../features/Accounts/hooks/useAccountQueries";

/** Whether the path lies at or below the given one, ignoring a trailing slash. */
function within(pathname: string, path: string): boolean {
    const current = pathname.replace(/\/+$/, "");
    return current === path || current.startsWith(path + "/");
}

/** A link of the navigation bar, marked while its page is shown. */
function NavItem({ to, active, children }: { to: string; active: boolean; children: ReactNode }) {
    return (
        <Nav.Link as={Link} to={to} eventKey={to} active={active} aria-current={active ? "page" : undefined}>
            {children}
        </Nav.Link>
    );
}

/**
 * The account menu on the right: profile, applications, security settings
 * and logout. It is there while the user is logged in, so it also keeps the
 * language and the theme shown in step with their profile.
 */
function AccountMenu({ pk }: { pk: number }) {
    const { t } = useTranslation();
    useProfileLanguage(pk);
    useProfileTheme(pk);
    const { pathname } = useLocation();
    const profile = useProfileQuery(pk).data;
    const name = [profile?.first_name, profile?.last_name].filter(Boolean).join(" ");
    const title = (
        <>
            <i className="bi bi-person-circle me-2" aria-hidden="true" />
            {profile?.first_name || profile?.username || t("nav.account")}
        </>
    );
    return (
        <NavDropdown
            title={title}
            id="account-menu"
            align="end"
            active={["/profile", "/applications", "/history", "/security"].some((path) => within(pathname, path))}
        >
            {profile && (
                <>
                    <NavDropdown.Header>
                        <div className="fw-semibold text-body">{name || profile.username}</div>
                        {name && <div className="small">{profile.username}</div>}
                    </NavDropdown.Header>
                    <NavDropdown.Divider />
                </>
            )}
            {[
                { to: "/profile", icon: "bi-person", label: t("nav.profile") },
                { to: "/applications", icon: "bi-card-checklist", label: t("nav.applications") },
                { to: "/history", icon: "bi-award", label: t("nav.history") },
                { to: "/security", icon: "bi-shield-lock", label: t("nav.security") },
            ].map(({ to, icon, label }) => (
                <NavDropdown.Item
                    key={to}
                    as={Link}
                    to={to}
                    eventKey={to}
                    active={within(pathname, to)}
                    aria-current={within(pathname, to) ? "page" : undefined}
                >
                    <i className={`bi ${icon} me-2`} aria-hidden="true" />
                    {label}
                </NavDropdown.Item>
            ))}
            <NavDropdown.Divider />
            <NavDropdown.Item as={Link} to="/logout" eventKey="/logout">
                <i className="bi bi-box-arrow-right me-2" aria-hidden="true" />
                {t("nav.logout")}
            </NavDropdown.Item>
        </NavDropdown>
    );
}

/** A count shown as a badge, with what it counts for screen readers. */
function CountBadge({ count, label }: { count: number; label: string }) {
    if (count === 0) return null;
    return (
        <>
            {" "}
            <span className="badge rounded-pill text-bg-danger ms-1">{count}</span>{" "}
            <span className="visually-hidden">{label}</span>
        </>
    );
}

/** A page of a menu; left out unless shown. */
type MenuPage = { to: string; icon: string; title: string; show: boolean; badge?: ReactNode };

/**
 * A menu of pages, marked while one of them is shown. Of nested pages only
 * the most specific one is marked: "All users" is not marked on /users/new.
 * It is left out if it would have no page.
 */
function PageMenu({ id, title, pages }: { id: string; title: ReactNode; pages: MenuPage[] }) {
    const { pathname } = useLocation();
    const shown = pages.filter((page) => page.show);
    if (shown.length === 0) return null;
    return (
        <NavDropdown title={title} id={id} active={shown.some((page) => within(pathname, page.to))}>
            {shown.map((page) => {
                const active =
                    within(pathname, page.to) &&
                    !shown.some((other) => other.to.startsWith(page.to + "/") && within(pathname, other.to));
                return (
                    <NavDropdown.Item
                        key={page.to}
                        as={Link}
                        to={page.to}
                        eventKey={page.to}
                        active={active}
                        aria-current={active ? "page" : undefined}
                    >
                        <i className={`bi ${page.icon} me-2`} aria-hidden="true" />
                        {page.title}
                        {page.badge}
                    </NavDropdown.Item>
                );
            })}
        </NavDropdown>
    );
}

/** The menu of the events: upcoming and past ones, and searching and creating them for those who may. */
function EventsMenu() {
    const { t } = useTranslation();
    const canCreate = useHasPermission("competition.add_event") === true;
    const canSearch = useHasPermission("competition.delete_event") === true;
    const pages = [
        { to: "/events", icon: "bi-calendar-event", title: t("nav.upcomingEvents"), show: true },
        { to: "/events/past", icon: "bi-clock-history", title: t("nav.pastEvents"), show: true },
        { to: "/events/search", icon: "bi-search", title: t("nav.searchEvents"), show: canSearch },
        { to: "/events/new", icon: "bi-calendar-plus", title: t("nav.newEvent"), show: canCreate },
    ];
    return <PageMenu id="events-menu" title={t("nav.events")} pages={pages} />;
}

/** The menu of the shop, for those who may see it: the items, and keeping the catalogue for those who may. */
function ShopMenu() {
    const { t } = useTranslation();
    const canView = useHasPermission(VIEW_ITEMS) === true;
    const canKeep = useHasPermission(CHANGE_ITEMS) === true;
    const canStock = useHasPermission(VIEW_STOCK) === true;
    const canOrder = useHasPermission(ORDER_ITEMS) === true;
    const canSeeOrders = useHasPermission(VIEW_ORDERS) === true;
    const canProcess = useHasPermission(PROCESS_ORDERS) === true;
    const canInvoice = useHasPermission(VIEW_INVOICES) === true;
    const pages = [
        { to: "/shop", icon: "bi-bag", title: t("nav.shopItems"), show: canView },
        { to: "/shop/basket", icon: "bi-basket", title: t("nav.shopBasket"), show: canOrder },
        { to: "/shop/orders", icon: "bi-receipt", title: t("nav.shopOrders"), show: canSeeOrders },
        { to: "/shop/process", icon: "bi-clipboard-check", title: t("nav.shopProcess"), show: canProcess },
        { to: "/shop/invoices", icon: "bi-cash-coin", title: t("nav.shopInvoices"), show: canInvoice },
        { to: "/shop/manage", icon: "bi-pencil-square", title: t("nav.shopManage"), show: canKeep },
        { to: "/shop/stock", icon: "bi-box-seam", title: t("nav.shopStock"), show: canStock },
    ];
    return <PageMenu id="shop-menu" title={t("nav.shop")} pages={pages} />;
}

/**
 * The menu of the user pages: the list of all users for every logged-in
 * user, adding a user for those who may, and the accounts awaiting
 * approval, with how many are waiting, for those who may see them.
 */
function UsersMenu() {
    const { t } = useTranslation();
    const canViewPending = useCanViewPendingAccounts() === true;
    const canAdd = useHasPermission(ADD_USERS) === true;
    const count = usePendingAccountsQuery(canViewPending).data?.length ?? 0;
    const pages = [
        { to: "/users", icon: "bi-people", title: t("nav.allUsers"), show: true },
        { to: "/users/new", icon: "bi-person-plus", title: t("nav.addUser"), show: canAdd },
        {
            to: "/users/pending",
            icon: "bi-person-check",
            title: t("nav.pendingAccounts"),
            show: canViewPending,
            badge: <CountBadge count={count} label={t("nav.waiting")} />,
        },
    ];
    const title = (
        <>
            {t("nav.users")}
            <CountBadge count={count} label={t("nav.accountsWaiting")} />
        </>
    );
    return <PageMenu id="users-menu" title={title} pages={pages} />;
}

/**
 * The admin menu: assigning referees to several competitions, for staff
 * members and invitors (see competition.assignment.can_assign), all grades, for staff members and the admins and observers
 * of a category (see competition.permissions.can_list_grades), and the
 * examinations, for those who may see them (see
 * referee.permissions.viewable_examinations), and the e-mail form, for those with the send e-mail permission (see
 * competition.mailing.can_send).
 */
function AdminMenu() {
    const { t } = useTranslation();
    const canView = useExaminationOptionsQuery().data?.can_view === true;
    const canListGrades = useGradeOptionsQuery().data?.can_list === true;
    const canAssign = useAssignmentOptionsQuery().data?.can_assign === true;
    const canMail = useMailOptionsQuery().data?.can_send === true;
    const pages = [
        { to: "/assignment", icon: "bi-grid-3x3-gap", title: t("nav.assignment"), show: canAssign },
        { to: "/grades", icon: "bi-123", title: t("nav.grades"), show: canListGrades },
        { to: "/exams", icon: "bi-mortarboard", title: t("nav.exams"), show: canView },
        { to: "/mail", icon: "bi-envelope", title: t("nav.mail"), show: canMail },
    ];
    return <PageMenu id="admin-menu" title={t("nav.admin")} pages={pages} />;
}

/** The menu of the system pages, for those with the permissions; left out otherwise. */
function SystemMenu() {
    const { t } = useTranslation();
    const canManageTasks = useCanManageTasks() === true;
    const canViewErrors = useCanViewErrors() === true;
    const pages = [
        { to: "/worker/schedules", icon: "bi-calendar-week", title: t("nav.scheduledJobs"), show: canManageTasks },
        { to: "/worker/history", icon: "bi-clock-history", title: t("nav.jobHistory"), show: canManageTasks },
        { to: "/errors", icon: "bi-bug", title: t("nav.errorLog"), show: canViewErrors },
    ];
    return <PageMenu id="system-menu" title={t("nav.system")} pages={pages} />;
}

/** The ranking, for those who may see it; by event for those who may see only that. */
function RankingItem() {
    const { t } = useTranslation();
    const { pathname } = useLocation();
    const canView = useHasPermission(VIEW_RANKING) === true;
    const canViewDetails = useHasPermission(VIEW_DETAILED_RANKING) === true;
    if (!canView && !canViewDetails) return null;
    return (
        <NavItem to={canView ? "/ranking" : "/ranking/events"} active={within(pathname, "/ranking")}>
            {t("nav.ranking")}
        </NavItem>
    );
}

export function Header() {
    const { t } = useTranslation();
    const { user } = useContext(UserContext);
    const { pathname } = useLocation();
    const loggedIn = Boolean(user.isAuthenticated);
    return (
        <Navbar expand="lg" className="bg-body-tertiary border-bottom shadow-sm" fixed="top" collapseOnSelect>
            <Container>
                <Navbar.Brand as={Link} to="/" className="d-inline-flex align-items-center fw-semibold">
                    <BrandMark className="me-2" />
                    {t("app")}
                </Navbar.Brand>
                <Navbar.Toggle aria-controls="main-navbar" label={t("nav.toggle")} />
                <Navbar.Collapse id="main-navbar">
                    <Nav className="me-auto">
                        {loggedIn && (
                            <>
                                <EventsMenu />
                                <RankingItem />
                                <ShopMenu />
                                <UsersMenu />
                                <AdminMenu />
                                <SystemMenu />
                            </>
                        )}
                    </Nav>
                    <Nav className="align-items-lg-center gap-lg-1">
                        <LanguageSwitcher />
                        <ThemeToggle />
                        {loggedIn && user.id !== undefined && <AccountMenu pk={user.id} />}
                        {!loggedIn && (
                            <NavItem to="/login" active={within(pathname, "/login")}>
                                <i className="bi bi-box-arrow-in-right me-2" aria-hidden="true" />
                                {t("nav.login")}
                            </NavItem>
                        )}
                    </Nav>
                </Navbar.Collapse>
            </Container>
        </Navbar>
    );
}
