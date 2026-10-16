/** @type {import("prettier").Config} */
const config = {
  semi: true,
  singleQuote: false,
  trailingComma: "all",
  printWidth: 100,
  tabWidth: 2,
  plugins: ["prettier-plugin-tailwindcss"],
  // Tailwind CSS 4 has no JS config: the plugin sorts classes against the theme in this file.
  tailwindStylesheet: "./app/globals.css",
};

export default config;
