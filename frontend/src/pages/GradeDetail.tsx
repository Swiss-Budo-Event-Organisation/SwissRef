import { useTranslation } from "react-i18next";
import { useParams } from "react-router-dom";
import GradeDetail from "../features/Grades/components/GradeDetail";

function GradeDetailPage() {
    const { t } = useTranslation();
    const pk = Number(useParams().pk);
    return (
        <>
            <h1 className="mb-3">{t("titles.grade")}</h1>
            {Number.isInteger(pk) ? <GradeDetail pk={pk} /> : null}
        </>
    );
}

export default GradeDetailPage;
