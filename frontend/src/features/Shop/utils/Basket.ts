import { useSyncExternalStore } from "react";
import { getUser } from "../../../lib/auth";

export type BasketLine = { variant: number; quantity: number; personalisation: string };

export type Basket = {
    /** Sent with the order, so that sending it twice places it once; new after every change. */
    key: string;
    lines: BasketLine[];
};

export const MAX_QUANTITY = 99;

const EMPTY: Basket = { key: "", lines: [] };
const listeners = new Set<() => void>();
let cache: { text: string | null; basket: Basket } = { text: null, basket: EMPTY };

/** The basket is kept in the browser, one for each user of it. */
const storageKey = () => `shopBasket.${getUser()}`;

function read(): Basket {
    const text = localStorage.getItem(storageKey());
    if (text !== cache.text) {
        let basket = EMPTY;
        try {
            const parsed = JSON.parse(text ?? "") as Basket;
            if (Array.isArray(parsed.lines)) basket = parsed;
        } catch {
            // Nothing stored, or not by this app.
        }
        cache = { text, basket };
    }
    return cache.basket;
}

/** A random UUID; crypto.randomUUID is only there on secure pages. */
function uuid(): string {
    const bytes = crypto.getRandomValues(new Uint8Array(16));
    bytes[6] = (bytes[6] & 0x0f) | 0x40;
    bytes[8] = (bytes[8] & 0x3f) | 0x80;
    const hex = Array.from(bytes, (byte) => byte.toString(16).padStart(2, "0")).join("");
    return hex.replace(/^(.{8})(.{4})(.{4})(.{4})/, "$1-$2-$3-$4-");
}

export function saveBasket(lines: BasketLine[]) {
    if (lines.length === 0) localStorage.removeItem(storageKey());
    else localStorage.setItem(storageKey(), JSON.stringify({ key: uuid(), lines }));
    listeners.forEach((listener) => listener());
}

/** Adds the pieces; the same size with the same text stays one line. */
export function addToBasket(added: BasketLine) {
    const lines = [...read().lines];
    const at = lines.findIndex(
        (line) => line.variant === added.variant && line.personalisation === added.personalisation,
    );
    if (at < 0) lines.push(added);
    else lines[at] = { ...lines[at], quantity: Math.min(lines[at].quantity + added.quantity, MAX_QUANTITY) };
    saveBasket(lines);
}

function subscribe(listener: () => void) {
    listeners.add(listener);
    window.addEventListener("storage", listener);
    return () => {
        listeners.delete(listener);
        window.removeEventListener("storage", listener);
    };
}

export function useBasket(): Basket {
    return useSyncExternalStore(subscribe, read);
}
