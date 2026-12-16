import { useTranslation } from "react-i18next";
import MailForm from "../features/Mail/components/MailForm";

function Mail() {
    const { t } = useTranslation();
    return (
        <>
            <h1 className="mb-3">{t("titles.mail")}</h1>
            <MailForm />
        </>
    );
}

export default Mail;
