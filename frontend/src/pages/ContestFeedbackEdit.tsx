import { useQuery } from "@tanstack/react-query";
import { Alert } from "react-bootstrap";
import { useTranslation } from "react-i18next";
import NotFound from "../components/NotFound";
import QueryStatus from "../components/QueryStatus";
import FeedbackForm from "../features/Feedback/components/FeedbackForm";
import { FeedbackType, getFeedback } from "../features/Feedback/utils/Feedback";
import { usePkParam } from "../hooks/usePkParam";
import { queryKeys } from "../lib/queryKeys";

function Edit({ id }: { id: number }) {
    const { t } = useTranslation("feedback");
    const query = useQuery({
        queryKey: queryKeys.feedbackEntry(id),
        queryFn: ({ signal }) => getFeedback(id, signal),
        // The form starts from the latest state, and no reload may reset it.
        gcTime: 0,
        refetchOnWindowFocus: false,
        refetchOnReconnect: false,
    });
    return (
        <QueryStatus<FeedbackType> query={query} title={t("editTitle")} loadError={t("listFailed")}>
            {(entry) =>
                entry.can_edit ? (
                    <FeedbackForm competition={entry.competition} entry={entry} />
                ) : (
                    <>
                        <h1>{t("editTitle")}</h1>
                        <Alert variant="warning">{t("cannotEdit")}</Alert>
                    </>
                )
            }
        </QueryStatus>
    );
}

/** Change a contest feedback entry. */
function ContestFeedbackEdit() {
    const id = usePkParam();
    if (id === undefined) return <NotFound />;
    return <Edit key={id} id={id} />;
}

export default ContestFeedbackEdit;
