import nextVitals from "eslint-config-next/core-web-vitals";
import nextTs from "eslint-config-next/typescript";

const config = [
  ...nextVitals,
  ...nextTs,
  { ignores: [".next/**", "next-env.d.ts", "coverage/**"] },
  {
    rules: {
      // Design rule: tokens only. Raw colours in class names or inline styles are rejected.
      "no-restricted-syntax": [
        "error",
        { selector: "Literal[value=/#[0-9a-fA-F]{6}\\b/]", message: "Use design tokens, not raw hex colours." },
        { selector: "JSXAttribute[name.name='style']", message: "Inline styles break the CSP and token rules." },
      ],
    },
  },
];
export default config;
