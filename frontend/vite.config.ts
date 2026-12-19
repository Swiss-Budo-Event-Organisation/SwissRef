import { defineConfig, type Plugin } from "vite";
import react from "@vitejs/plugin-react";

// Node's process, without needing @types/node.
const { env } = (globalThis as unknown as { process: { env: Record<string, string | undefined> } }).process;
const usePolling = env.VITE_USE_POLLING === "true";
// Set by the release (SWISSREF_VERSION build argument of the image); "dev" otherwise.
const version = env.SWISSREF_VERSION || "dev";

/** A short hash of the text, to tell builds apart. */
function hash(text: string): string {
    let value = 5381;
    for (let i = 0; i < text.length; i++) value = (value * 33) ^ text.charCodeAt(i);
    return (value >>> 0).toString(36);
}

/**
 * Builds the service worker (src/sw/sw.ts) as /sw.js and fills in the
 * built files it caches on install, and a version that changes with them,
 * so browsers install the worker of every new build.
 */
function serviceWorker(): Plugin {
    return {
        name: "swissref-service-worker",
        apply: "build",
        enforce: "post",
        generateBundle(_options, bundle) {
            const worker = bundle["sw.js"];
            if (worker?.type !== "chunk") return;
            if (worker.imports.length > 0) {
                this.error("The service worker must not share code with the app: it is loaded on its own.");
            }
            const files = Object.keys(bundle)
                .filter((name) => name !== "sw.js" && !name.endsWith(".html") && !name.endsWith(".map"))
                .sort()
                .map((name) => `/${name}`);
            worker.code = worker.code
                .replace(/(["'`])__SWISSREF_PRECACHE__\1/, JSON.stringify(JSON.stringify(files)))
                .replaceAll("__SWISSREF_VERSION__", `${version}-${hash(files.join("\n"))}`);
        },
    };
}

// https://vite.dev/config/
export default defineConfig({
    base: "/",
    plugins: [react(), serviceWorker()],
    // The version shown in the footer, from the SWISSREF_VERSION environment variable.
    define: {
        __APP_VERSION__: JSON.stringify(version),
    },
    build: {
        rolldownOptions: {
            // The service worker is built beside the app, at a fixed address.
            input: { index: "index.html", sw: "src/sw/sw.ts" },
            output: {
                entryFileNames: (chunk) => (chunk.name === "sw" ? "sw.js" : "assets/[name]-[hash].js"),
            },
        },
    },
    preview: {
        port: 8080,
        strictPort: true,
    },
    server: {
        port: 8080,
        strictPort: true,
        host: true,
        origin: "http://localhost:8080",
        // File change events don't reach a container through a bind mount from
        // Windows or macOS, so the Docker setup polls for changes instead.
        watch: usePolling ? { usePolling: true, interval: 300 } : undefined,
    },
});
