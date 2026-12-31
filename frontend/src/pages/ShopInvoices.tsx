import { useTranslation } from "react-i18next";
import RestrictedPage from "../components/RestrictedPage";
import Invoices from "../features/Shop/components/Invoices";
import { useHasPermission, VIEW_INVOICES } from "../hooks/usePermissions";

function ShopInvoices() {
    const { t } = useTranslation(["shop", "common"]);
    return (
        <RestrictedPage
            allowed={useHasPermission(VIEW_INVOICES)}
            title={t("common:titles.shopInvoices")}
            intro={t("invoices.intro")}
            forbidden={t("invoices.forbidden")}
        >
            <Invoices />
        </RestrictedPage>
    );
}

export default ShopInvoices;
