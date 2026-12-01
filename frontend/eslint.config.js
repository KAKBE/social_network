import js from "@eslint/js";
import vue from "eslint-plugin-vue";
import globals from "globals";

export default [
  { ignores: ["dist/**"] },
  js.configs.recommended,
  ...vue.configs["flat/essential"],
  {
    files: ["**/*.{js,vue}"],
    languageOptions: {
      ecmaVersion: "latest",
      sourceType: "module",
      globals: { ...globals.browser },
    },
    rules: { "vue/multi-word-component-names": "off" },
  },
  {
    files: ["*.config.js", "src/**/*.test.js"],
    languageOptions: { globals: { ...globals.node } },
  },
];
