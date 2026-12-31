import { Button, Form } from "react-bootstrap";
import { useTranslation } from "react-i18next";
import { PAGE_SIZES } from "../hooks/usePaging";

type PageControlsProps = {
    size: number;
    page: number;
    pages: number;
    onPage: (page: number) => void;
    onSize: (size: string) => void;
};

/** Chooses how many are listed per page, and the page. */
function PageControls({ size, page, pages, onPage, onSize }: PageControlsProps) {
    const { t } = useTranslation("shop");
    return (
        <div className="d-flex flex-wrap align-items-center justify-content-between gap-2 mb-4">
            <Form.Group controlId="page-size" className="d-flex align-items-center gap-2">
                <Form.Label className="mb-0">{t("paging.size")}</Form.Label>
                <Form.Select size="sm" className="w-auto" value={size} onChange={(e) => onSize(e.target.value)}>
                    {PAGE_SIZES.map((entry) => (
                        <option key={entry} value={entry}>
                            {entry}
                        </option>
                    ))}
                </Form.Select>
            </Form.Group>
            {pages > 1 && (
                <div className="d-flex align-items-center gap-2">
                    <Button
                        variant="outline-secondary"
                        size="sm"
                        aria-label={t("paging.previous")}
                        disabled={page === 1}
                        onClick={() => onPage(page - 1)}
                    >
                        <i className="bi bi-chevron-left" aria-hidden="true" />
                    </Button>
                    <span>{t("paging.page", { page, pages })}</span>
                    <Button
                        variant="outline-secondary"
                        size="sm"
                        aria-label={t("paging.next")}
                        disabled={page === pages}
                        onClick={() => onPage(page + 1)}
                    >
                        <i className="bi bi-chevron-right" aria-hidden="true" />
                    </Button>
                </div>
            )}
        </div>
    );
}

export default PageControls;
