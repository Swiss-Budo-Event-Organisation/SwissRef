/// <reference types="vite/client" />

/** The app's version from the SWISSREF_VERSION environment variable ("dev" without it), set by `define` in vite.config.ts. */
declare const __APP_VERSION__: string;

/** The settings Vite builds into the app, see frontend/README.md. */
interface ImportMetaEnv {
    /** Where the API is, e.g. "http://localhost:8000"; the app's own host if empty. */
    readonly VITE_API_URL?: string;
}

interface ImportMeta {
    readonly env: ImportMetaEnv;
}
