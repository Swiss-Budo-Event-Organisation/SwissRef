import { matchRoutes, createBrowserRouter, type RouteObject } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import source from "./App.tsx?raw";
import { mockAppRequests, renderApp } from "./test/app";

/*
 * Every route of App.tsx can be reached. The routes declared in its source are
 * compared with the ones the router gets, as a declaration can be lost on the
 * way, and every page is compared with the declarations.
 */

vi.mock("./lib/api", () => {
    const api = { get: vi.fn(), post: vi.fn(), put: vi.fn(), patch: vi.fn(), delete: vi.fn() };
    return { default: api, api, getRequest: vi.fn() };
});

// Passes everything through, and records the routes the app creates its router with.
vi.mock("react-router-dom", async (importOriginal) => {
    const actual = await importOriginal<typeof import("react-router-dom")>();
    return { ...actual, createBrowserRouter: vi.fn(actual.createBrowserRouter) };
});

/** The paths of `protectedRoute("…", …)` and `<Route path="…">`, without "/" and "*". */
const declared = [...source.matchAll(/protectedRoute\(\s*"([^"]+)"|<Route\s+path="([^"]+)"/g)]
    .map((match) => match[1] ?? match[2])
    .filter((path) => path !== "/" && path !== "*");

/** The files of the pages, such as "./pages/Login". */
const pages = Object.keys(import.meta.glob("./pages/*.tsx"))
    .filter((file) => !file.endsWith(".test.tsx"))
    .map((file) => file.replace(/\.tsx$/, ""));

beforeEach(mockAppRequests);

function appRoutes(): RouteObject[] {
    renderApp("/does-not-exist");
    return vi.mocked(createBrowserRouter).mock.lastCall![0];
}

describe("the routes of the app", () => {
    it("are all reachable", () => {
        const routes = appRoutes();
        // Any value does for a parameter such as ":pk".
        const unreachable = declared.filter((path) => {
            const matches = matchRoutes(routes, `/${path.replace(/:\w+/g, "1")}`) ?? [];
            const matched = matches[matches.length - 1]?.route.path;
            return matched !== path;
        });
        expect(declared.length).toBeGreaterThan(0);
        expect(unreachable).toEqual([]);
    });

    it("are declared once each", () => {
        expect(declared.filter((path, index) => declared.indexOf(path) !== index)).toEqual([]);
    });

    it("include every page", () => {
        const withoutRoute = pages.filter((page) => {
            const name = source.match(new RegExp(`const (\\w+) = lazy\\(\\(\\) => import\\("${page}"\\)\\)`))?.[1];
            // Used in a protectedRoute() or as an element, directly or through a wrapper.
            return !name || !new RegExp(`protectedRoute\\([^)]*,\\s*${name}\\)|<${name}[\\s/>]`).test(source);
        });
        expect(pages.length).toBeGreaterThan(0);
        expect(withoutRoute).toEqual([]);
    });
});
