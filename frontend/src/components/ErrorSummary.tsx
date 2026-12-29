import { Alert } from "react-bootstrap";

/**
 * The errors of a form that belong to no single field, one alert each. A
 * refused form gets its focus here, see useFocusOnError.
 */
function ErrorSummary({ messages }: { messages: string[] | undefined }) {
    return messages?.map((message) => (
        <Alert key={message} variant="danger" tabIndex={-1} data-error-summary>
            {message}
        </Alert>
    ));
}

export default ErrorSummary;
