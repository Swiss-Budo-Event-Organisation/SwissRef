import { useTranslation } from "react-i18next";
import { useParams } from "react-router-dom";
import ExaminationForm from "../features/Examinations/components/ExaminationForm";

function ExaminationEdit() {
    const { t } = useTranslation();
    const pk = Number(useParams().pk);
    return (
        <>
            <h1 className="mb-3">{t("titles.editExam")}</h1>
            {Number.isInteger(pk) ? <ExaminationForm pk={pk} /> : null}
        </>
    );
}

export default ExaminationEdit;
