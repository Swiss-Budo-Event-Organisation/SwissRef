import { useTranslation } from "react-i18next";
import ExaminationList from "../features/Examinations/components/ExaminationList";

function Examinations() {
    const { t } = useTranslation();
    return (
        <>
            <h1 className="mb-3">{t("titles.exams")}</h1>
            <ExaminationList />
        </>
    );
}

export default Examinations;
