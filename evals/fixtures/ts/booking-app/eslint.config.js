import tseslint from "typescript-eslint";

export default tseslint.config(
  { ignores: ["scripts/"] },
  ...tseslint.configs.recommended,
  { rules: {} },
);
