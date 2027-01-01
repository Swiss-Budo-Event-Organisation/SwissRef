import { ComponentType, lazy, useContext, useEffect, useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { Route, createBrowserRouter, createRoutesFromElements, RouterProvider, useNavigate } from "react-router-dom";
import LoadingIndicator from "./components/LoadingIndicator";
import { UserContext } from "./layouts/UserContext";
import { logout } from "./lib/allauth";
import { clearTokens } from "./lib/auth";
import { turnOffPush } from "./lib/push";
import { useRefetchOnLanguageChange } from "./hooks/useRefetchOnLanguageChange";

const Assignment = lazy(() => import("./pages/Assignment"));
const AssignmentOverview = lazy(() => import("./pages/AssignmentOverview"));
const AssignmentGrid = lazy(() => import("./pages/AssignmentGrid"));
const CompetitionAttendance = lazy(() => import("./pages/CompetitionAttendance"));
const ContestFeedback = lazy(() => import("./pages/ContestFeedback"));
const ContestFeedbackEdit = lazy(() => import("./pages/ContestFeedbackEdit"));
const CompetitionGrades = lazy(() => import("./pages/CompetitionGrades"));
const CompetitionInvitation = lazy(() => import("./pages/CompetitionInvitation"));
const ConfirmEmail = lazy(() => import("./pages/ConfirmEmail"));
const Dashboard = lazy(() => import("./pages/Dashboard"));
const EventOverview = lazy(() => import("./pages/EventOverview"));
const EventCreate = lazy(() => import("./pages/EventCreate"));
const EventDetail = lazy(() => import("./pages/EventDetail"));
const EventEdit = lazy(() => import("./pages/EventEdit"));
const EventSearch = lazy(() => import("./pages/EventSearch"));
const EventApplicationsOverview = lazy(() => import("./pages/EventApplicationsOverview"));
const EventExpenses = lazy(() => import("./pages/EventExpenses"));
const Mail = lazy(() => import("./pages/Mail"));
const Legal = lazy(() => import("./pages/Legal"));
const Login = lazy(() => import("./pages/Login"));
const MainLayout = lazy(() => import("./layouts/MainLayout"));
const PastEvents = lazy(() => import("./pages/PastEvents"));
const NotFound = lazy(() => import("./components/NotFound"));
const Onboarding = lazy(() => import("./pages/Onboarding"));
const PendingAccounts = lazy(() => import("./pages/PendingAccounts"));
const WorkerSchedules = lazy(() => import("./pages/WorkerSchedules"));
const Examinations = lazy(() => import("./pages/Examinations"));
const ExaminationCreate = lazy(() => import("./pages/ExaminationCreate"));
const ExaminationEdit = lazy(() => import("./pages/ExaminationEdit"));
const ExaminationDetailPage = lazy(() => import("./pages/ExaminationDetail"));
const Grades = lazy(() => import("./pages/Grades"));
const GradeDetailPage = lazy(() => import("./pages/GradeDetail"));
const ErrorLogPage = lazy(() => import("./pages/ErrorLog"));
const ErrorLogDetailPage = lazy(() => import("./pages/ErrorLogDetail"));
const WorkerHistory = lazy(() => import("./pages/WorkerHistory"));
const ProtectedRoute = lazy(() => import("./components/ProtectedRoute"));
const Register = lazy(() => import("./pages/Register"));
const Shop = lazy(() => import("./pages/Shop"));
const ShopItem = lazy(() => import("./pages/ShopItem"));
const ShopManage = lazy(() => import("./pages/ShopManage"));
const ShopItemEdit = lazy(() => import("./pages/ShopItemEdit"));
const ShopStock = lazy(() => import("./pages/ShopStock"));
const ShopBasket = lazy(() => import("./pages/ShopBasket"));
const ShopOrders = lazy(() => import("./pages/ShopOrders"));
const ShopProcess = lazy(() => import("./pages/ShopProcess"));
const ShopInvoices = lazy(() => import("./pages/ShopInvoices"));
const Security = lazy(() => import("./pages/Security"));
const UserApplications = lazy(() => import("./pages/UserApplications"));
const Ranking = lazy(() => import("./pages/Ranking"));
const RankingEvents = lazy(() => import("./pages/RankingEvents"));
const GradesHistory = lazy(() => import("./pages/GradesHistory"));
const UserProfile = lazy(() => import("./pages/UserProfile"));
const Users = lazy(() => import("./pages/Users"));
const UserCreate = lazy(() => import("./pages/UserCreate"));
const SetPassword = lazy(() => import("./pages/SetPassword"));
const ForgotPassword = lazy(() => import("./pages/ForgotPassword"));
const ResetPassword = lazy(() => import("./pages/ResetPassword"));

/**
 * Turns push notifications off on this device, ends the session on the
 * server, which also revokes the tokens, then forgets everything loaded
 * for the user; the theme is kept.
 */
function Logout() {
    const { setUser } = useContext(UserContext);
    const queryClient = useQueryClient();
    const navigate = useNavigate();
    // The user is forgotten before leaving, or the login page would still see them.
    useEffect(() => {
        turnOffPush()
            .catch(() => {
                /* The device may still get notifications until the server drops it. */
            })
            .then(logout)
            .catch(() => {
                /* The tokens are cleared locally anyway. */
            })
            .finally(() => {
                queryClient.clear();
                setUser({ id: undefined, isAuthenticated: false });
                navigate("/login", { replace: true });
            });
    }, [queryClient, setUser, navigate]);
    return <LoadingIndicator />;
}

/** Registering is for new users, so whoever is logged in is logged out. */
function RegisterandLogout() {
    const { user, setUser } = useContext(UserContext);
    // Before the form renders: its first requests must not carry the old user's token.
    useState(() => clearTokens());
    useEffect(() => {
        if (user.isAuthenticated) setUser({ id: undefined, isAuthenticated: false });
    }, [user.isAuthenticated, setUser]);
    return <Register />;
}

/** A page for logged-in users; see ProtectedRoute. */
function protectedRoute(path: string, Page: ComponentType) {
    return (
        <Route
            path={path}
            element={
                <ProtectedRoute>
                    <Page />
                </ProtectedRoute>
            }
        />
    );
}

/** The pages; MainLayout shows a loading indicator while one is loaded. */
const routes = createRoutesFromElements(
    <Route path="/" element={<MainLayout />}>
        <Route
            index
            element={
                <ProtectedRoute>
                    <Dashboard />
                </ProtectedRoute>
            }
        />
        {protectedRoute("events/", EventOverview)}
        {protectedRoute("events/new", EventCreate)}
        {protectedRoute("events/past", PastEvents)}
        {protectedRoute("events/search", EventSearch)}
        {protectedRoute("events/:pk/details", EventApplicationsOverview)}
        {protectedRoute("events/:pk/expenses", EventExpenses)}
        {protectedRoute("events/:pk/edit", EventEdit)}
        {protectedRoute("events/:pk", EventDetail)}
        {protectedRoute("competitions/:pk/attendance/grades", CompetitionGrades)}
        {
            (protectedRoute("competitions/:pk/attendance", CompetitionAttendance),
            protectedRoute("competitions/:pk/feedback", ContestFeedback),
            protectedRoute("feedback/:pk/edit", ContestFeedbackEdit))
        }
        {protectedRoute("competitions/:pk/invitation", CompetitionInvitation)}
        {protectedRoute("users", Users)}
        {protectedRoute("users/new", UserCreate)}
        {protectedRoute("profile", UserProfile)}
        {protectedRoute("applications", UserApplications)}
        {protectedRoute("history", GradesHistory)}
        {protectedRoute("security", Security)}
        {protectedRoute("onboarding", Onboarding)}
        {protectedRoute("users/pending", PendingAccounts)}
        {protectedRoute("exams", Examinations)}
        {protectedRoute("exams/new", ExaminationCreate)}
        {protectedRoute("exams/:pk/edit", ExaminationEdit)}
        {protectedRoute("exams/:pk", ExaminationDetailPage)}
        {protectedRoute("shop", Shop)}
        {protectedRoute("shop/items/:pk", ShopItem)}
        {protectedRoute("shop/manage", ShopManage)}
        {protectedRoute("shop/manage/items/new", ShopItemEdit)}
        {protectedRoute("shop/manage/items/:pk", ShopItemEdit)}
        {protectedRoute("shop/stock", ShopStock)}
        {protectedRoute("shop/basket", ShopBasket)}
        {protectedRoute("shop/orders", ShopOrders)}
        {protectedRoute("shop/process", ShopProcess)}
        {protectedRoute("shop/invoices", ShopInvoices)}
        {protectedRoute("assignment", Assignment)}
        {protectedRoute("assignment/grid", AssignmentGrid)}
        {protectedRoute("assignment/overview", AssignmentOverview)}
        {protectedRoute("mail", Mail)}
        {protectedRoute("ranking", Ranking)}
        {protectedRoute("ranking/events", RankingEvents)}
        {protectedRoute("grades", Grades)}
        {protectedRoute("grades/:pk", GradeDetailPage)}
        {protectedRoute("worker/schedules", WorkerSchedules)}
        {protectedRoute("worker/history", WorkerHistory)}
        {protectedRoute("errors", ErrorLogPage)}
        {protectedRoute("errors/:pk", ErrorLogDetailPage)}
        <Route path="confirm-email" element={<ConfirmEmail />} />
        <Route path="set-password" element={<SetPassword />} />
        <Route path="forgot-password" element={<ForgotPassword />} />
        <Route path="reset-password" element={<ResetPassword />} />
        <Route path="legal" element={<Legal />} />
        <Route path="login" element={<Login />} />
        <Route path="logout" element={<Logout />} />
        <Route path="register" element={<RegisterandLogout />} />
        <Route path="*" element={<NotFound />} />
    </Route>,
);

function App() {
    useRefetchOnLanguageChange();
    // Created once: a new router on every render would lose the navigation state.
    const [router] = useState(() => createBrowserRouter(routes));
    return <RouterProvider router={router} />;
}

export default App;
