import { useTranslation } from "react-i18next";
import ExaminationForm from "../features/Examinations/components/ExaminationForm";

function ExaminationCreate() {
    const { t } = useTranslation();
    return (
        <>
            <h1 className="mb-3">{t("titles.newExam")}</h1>
            <ExaminationForm />
        </>
    );
}

export default ExaminationCreate;
