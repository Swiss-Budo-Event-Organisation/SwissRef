import { usePkParam } from "../hooks/usePkParam";
import FeedbackForm from "../features/Feedback/components/FeedbackForm";
import NotFound from "../components/NotFound";

/** Feedback on single contests of a competition, for its head referees and observers. */
function ContestFeedback() {
    const id = usePkParam();
    if (id === undefined) return <NotFound />;
    return <FeedbackForm key={id} competition={id} />;
}

export default ContestFeedback;
