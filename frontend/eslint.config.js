import js from "@eslint/js";
import globals from "globals";
import jsxA11y from "eslint-plugin-jsx-a11y-x";
import reactHooks from "eslint-plugin-react-hooks";
import reactRefresh from "eslint-plugin-react-refresh";
import prettier from "eslint-config-prettier";
import tseslint from "typescript-eslint";

export default tseslint.config(
    { ignores: ["dist", "coverage"] },
    {
        extends: [js.configs.recommended, ...tseslint.configs.recommended],
        files: ["**/*.{ts,tsx}"],
        languageOptions: {
            ecmaVersion: "latest",
            globals: globals.browser,
        },
        plugins: {
            "react-hooks": reactHooks,
            "react-refresh": reactRefresh,
        },
        rules: {
            ...reactHooks.configs.recommended.rules,
            "react-refresh/only-export-components": ["warn", { allowConstantExport: true }],
            // The comma operator keeps only its last value, which once dropped routes silently.
            "no-sequences": ["error", { allowInParentheses: false }],
        },
    },
    // Accessibility of the JSX: labels, roles, alt texts, keyboard access.
    {
        files: ["**/*.tsx"],
        ...jsxA11y.configs.recommended,
        settings: {
            "jsx-a11y-x": {
                // react-bootstrap components render these elements.
                components: {
                    Button: "button",
                    "Form.Control": "input",
                    "Form.Select": "select",
                    "Form.Check": "input",
                },
            },
        },
    },
    // Last: turns off the rules that Prettier's formatting would conflict with.
    prettier,
);
