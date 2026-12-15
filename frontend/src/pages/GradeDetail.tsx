import BackButton from "../components/BackButton";
import { useTranslation } from "react-i18next";
import { useParams } from "react-router-dom";
import GradeDetail from "../features/Grades/components/GradeDetail";

function GradeDetailPage() {
    const { t } = useTranslation(["common", "grades"]);
    const pk = Number(useParams().pk);
    return (
        <>
            <div className="mb-3">
                <BackButton to="/grades">{t("grades:list.back")}</BackButton>
            </div>
            <h1 className="mb-3">{t("titles.grade")}</h1>
            {Number.isInteger(pk) ? <GradeDetail pk={pk} /> : null}
        </>
    );
}

export default GradeDetailPage;
