import { usePkParam } from "../hooks/usePkParam";
import OwnExpenses from "../features/Events/components/OwnExpenses";
import NotFound from "../components/NotFound";

/** The expenses of the logged-in referee at an event, to check and confirm. */
function EventExpensesPage() {
    const id = usePkParam();
    if (id === undefined) return <NotFound />;
    return <OwnExpenses event={id} />;
}

export default EventExpensesPage;
