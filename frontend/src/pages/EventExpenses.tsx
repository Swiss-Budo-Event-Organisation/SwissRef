import { useTranslation } from "react-i18next";
import { usePkParam } from "../hooks/usePkParam";
import BackButton from "../components/BackButton";
import OwnExpenses from "../features/Events/components/OwnExpenses";
import NotFound from "../components/NotFound";

/** The expenses of the logged-in referee at an event, to check and confirm. */
function EventExpensesPage() {
    const { t } = useTranslation("grades");
    const id = usePkParam();
    if (id === undefined) return <NotFound />;
    return (
        <>
            <div className="mb-3">
                <BackButton to={`/events/${id}`}>{t("page.back")}</BackButton>
            </div>
            <OwnExpenses event={id} />
        </>
    );
}

export default EventExpensesPage;
