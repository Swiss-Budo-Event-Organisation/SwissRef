import { ReactNode } from "react";
import { Link } from "react-router-dom";

/**
 * The way back from a subpage, a button with an arrow and the name of the
 * page it leads to, e.g. "Back to the event". Every page that belongs to
 * another has one, first among its actions, or above its heading where it
 * has no other actions.
 */
function BackButton({ to, children }: { to: string; children: ReactNode }) {
    return (
        <Link to={to} className="btn btn-outline-secondary">
            <i className="bi bi-arrow-left" aria-hidden="true" /> {children}
        </Link>
    );
}

export default BackButton;
