import { useTranslation } from "react-i18next";
import RestrictedPage from "../components/RestrictedPage";
import OrderList from "../features/Shop/components/OrderList";
import { useHasPermission, VIEW_ORDERS } from "../hooks/usePermissions";

function ShopOrders() {
    const { t } = useTranslation(["shop", "common"]);
    return (
        <RestrictedPage
            allowed={useHasPermission(VIEW_ORDERS)}
            title={t("common:titles.shopOrders")}
            intro={t("orders.intro")}
            forbidden={t("orders.forbidden")}
        >
            <OrderList />
        </RestrictedPage>
    );
}

export default ShopOrders;
