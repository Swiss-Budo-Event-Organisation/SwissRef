import BackButton from "../components/BackButton";
import { useTranslation } from "react-i18next";
import { useParams } from "react-router-dom";
import ExaminationDetail from "../features/Examinations/components/ExaminationDetail";

function ExaminationDetailPage() {
    const { t } = useTranslation(["common", "exams"]);
    const pk = Number(useParams().pk);
    return (
        <>
            <div className="mb-3">
                <BackButton to="/exams">{t("exams:back")}</BackButton>
            </div>
            <h1 className="mb-3">{t("titles.exam")}</h1>
            {Number.isInteger(pk) ? <ExaminationDetail pk={pk} /> : null}
        </>
    );
}

export default ExaminationDetailPage;
