import { useTranslation } from "react-i18next";
import Ranking from "../features/Ranking/components/Ranking";

function RankingPage({ details = false }: { details?: boolean }) {
    const { t } = useTranslation();
    return (
        <>
            <h1 className="mb-3">{t("titles.ranking")}</h1>
            <Ranking details={details} />
        </>
    );
}

export default RankingPage;
