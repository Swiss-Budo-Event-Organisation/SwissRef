import { useTranslation } from "react-i18next";
import RestrictedPage from "../components/RestrictedPage";
import Ranking from "../features/Ranking/components/Ranking";
import { useHasPermission, VIEW_DETAILED_RANKING, VIEW_RANKING } from "../hooks/usePermissions";

function RankingPage({ details = false }: { details?: boolean }) {
    const { t } = useTranslation(["common", "ranking"]);
    const allowed = useHasPermission(details ? VIEW_DETAILED_RANKING : VIEW_RANKING);
    return (
        <RestrictedPage
            allowed={allowed}
            title={t("titles.ranking")}
            forbidden={t(details ? "ranking:forbiddenDetails" : "ranking:forbidden")}
        >
            <Ranking details={details} />
        </RestrictedPage>
    );
}

export default RankingPage;
