import { useTranslation } from "react-i18next";
import GradeList from "../features/Grades/components/GradeList";

function Grades() {
    const { t } = useTranslation();
    return (
        <>
            <h1 className="mb-3">{t("titles.grades")}</h1>
            <GradeList />
        </>
    );
}

export default Grades;
