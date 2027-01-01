import { ReactNode } from "react";
import { Alert } from "react-bootstrap";
import LoadingIndicator from "./LoadingIndicator";

type RestrictedPageProps = {
    /** Whether the user may see the page; undefined while that is not known. */
    allowed: boolean | undefined;
    title: string;
    intro?: ReactNode;
    /** Why the user may not see it. */
    forbidden: string;
    children: ReactNode;
};

/** A page only some users may see: its heading and, for them, the intro and the content. */
function RestrictedPage({ allowed, title, intro, forbidden, children }: RestrictedPageProps) {
    if (allowed === undefined) return <LoadingIndicator />;
    return (
        <>
            <h1 className="mb-3">{title}</h1>
            {allowed ? (
                <>
                    {intro && <p className="text-body-secondary">{intro}</p>}
                    {children}
                </>
            ) : (
                <Alert variant="warning">{forbidden}</Alert>
            )}
        </>
    );
}

export default RestrictedPage;
