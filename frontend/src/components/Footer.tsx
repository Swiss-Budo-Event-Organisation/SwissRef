import { Trans, useTranslation } from "react-i18next";
import { Link } from "react-router-dom";

const LINK_CLASS = "link-body-emphasis link-underline-opacity-25 link-underline-opacity-100-hover";

export function Footer() {
    const { t } = useTranslation();
    return (
        <footer className="bg-body-tertiary border-top text-body-secondary mt-5">
            <div className="container py-3 py-xl-4">
                <Trans
                    i18nKey="footer.copyright"
                    values={{ year: new Date().getFullYear() }}
                    components={{
                        // The texts of the links come from the translation.
                        // eslint-disable-next-line jsx-a11y-x/anchor-has-content
                        sbeo: <a href="https://sbeo.ch" target="_blank" className={LINK_CLASS} />,
                        authors: (
                            // eslint-disable-next-line jsx-a11y-x/anchor-has-content
                            <a
                                href="https://github.com/Swiss-Budo-Event-Organisation/SwissRef/graphs/contributors"
                                target="_blank"
                                className={LINK_CLASS}
                            />
                        ),
                    }}
                />
                <span> · v{__APP_VERSION__}</span>
                <span>
                    {" · "}
                    <Link to="/legal" className={LINK_CLASS}>
                        {t("titles.legal")}
                    </Link>
                </span>
            </div>
        </footer>
    );
}
