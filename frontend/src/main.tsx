import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { QueryClientProvider } from "@tanstack/react-query";
import "./styles/main.scss";
import "./i18n";
import App from "./App.tsx";
import QueryDevtools from "./components/QueryDevtools.tsx";
import { createQueryClient } from "./lib/queryClient";
import { registerServiceWorker } from "./lib/serviceWorker";

const queryClient = createQueryClient();

createRoot(document.getElementById("root")!).render(
    <StrictMode>
        <QueryClientProvider client={queryClient}>
            <App />
            <QueryDevtools />
        </QueryClientProvider>
    </StrictMode>,
);

registerServiceWorker();
