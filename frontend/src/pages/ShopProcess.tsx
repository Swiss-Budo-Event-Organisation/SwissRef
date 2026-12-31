import { useTranslation } from "react-i18next";
import RestrictedPage from "../components/RestrictedPage";
import ProcessOrders from "../features/Shop/components/ProcessOrders";
import { PROCESS_ORDERS, useHasPermission } from "../hooks/usePermissions";

function ShopProcess() {
    const { t } = useTranslation(["shop", "common"]);
    return (
        <RestrictedPage
            allowed={useHasPermission(PROCESS_ORDERS)}
            title={t("common:titles.shopProcess")}
            intro={t("process.intro")}
            forbidden={t("process.forbidden")}
        >
            <ProcessOrders />
        </RestrictedPage>
    );
}

export default ShopProcess;
