import { defineConfig, globalIgnores } from "eslint/config";
import nextVitals from "eslint-config-next/core-web-vitals";

const eslintConfig = defineConfig([
  ...nextVitals,
  globalIgnores([".next/**", ".next-e2e/**", "e2e/**", "out/**", "node_modules/**"]),
]);

export default eslintConfig;
