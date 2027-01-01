import { useTranslation } from "react-i18next";
import { useContext } from "react";
import NotFound from "../components/NotFound";
import GradesHistoryContent from "../features/Grades/components/GradesHistory";
import { UserContext } from "../layouts/UserContext";

function GradesHistory() {
    const { t } = useTranslation();
    const { user } = useContext(UserContext);
    if (user.id === undefined) return <NotFound />;
    return (
        <>
            <h1 className="mb-4">{t("titles.history")}</h1>
            <GradesHistoryContent user={user.id} />
        </>
    );
}

export default GradesHistory;
