import { useTranslation } from "react-i18next";
import RestrictedPage from "../components/RestrictedPage";
import StockOverview from "../features/Shop/components/StockOverview";
import { useHasPermission, VIEW_STOCK } from "../hooks/usePermissions";

function ShopStock() {
    const { t } = useTranslation(["shop", "common"]);
    return (
        <RestrictedPage
            allowed={useHasPermission(VIEW_STOCK)}
            title={t("common:titles.shopStock")}
            intro={t("stock.intro")}
            forbidden={t("stock.forbidden")}
        >
            <StockOverview />
        </RestrictedPage>
    );
}

export default ShopStock;
