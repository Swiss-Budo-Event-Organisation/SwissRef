import { useEffect } from "react";
import { sendFeedback } from "../utils/Outbox";

/** How often waiting entries are tried again: a weak network often sends no "online" event. */
const RETRY_EVERY = 30_000;

/** Sends the feedback kept on this device, wherever in the app the user is. */
export function useSendFeedback(user: number | undefined) {
    useEffect(() => {
        if (user === undefined) return;
        const send = () => void sendFeedback();
        send();
        window.addEventListener("online", send);
        const timer = window.setInterval(send, RETRY_EVERY);
        return () => {
            window.removeEventListener("online", send);
            window.clearInterval(timer);
        };
    }, [user]);
}
