import { useTranslation } from "react-i18next";
import RestrictedPage from "../components/RestrictedPage";
import BasketView from "../features/Shop/components/BasketView";
import { ORDER_ITEMS, useHasPermission } from "../hooks/usePermissions";

function ShopBasket() {
    const { t } = useTranslation(["shop", "common"]);
    return (
        <RestrictedPage
            allowed={useHasPermission(ORDER_ITEMS)}
            title={t("common:titles.shopBasket")}
            intro={t("basket.intro")}
            forbidden={t("basket.forbidden")}
        >
            <BasketView />
        </RestrictedPage>
    );
}

export default ShopBasket;
