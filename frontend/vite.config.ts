import { readFileSync } from "node:fs";
import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";

const packageJson = JSON.parse(
  readFileSync(new URL("./package.json", import.meta.url), "utf8"),
) as { version: string };
const appVersion = packageJson.version;

const REACT_PACKAGES = new Set([
  "react",
  "react-dom",
  "scheduler",
  "react-is",
  "prop-types",
]);

const RECHARTS_PACKAGES = new Set([
  "recharts",
  "recharts-scale",
  "react-smooth",
  "victory-vendor",
  "eventemitter3",
  "fast-equals",
  "decimal.js-light",
  "clsx",
  "tiny-invariant",
]);

const MARKDOWN_EXACT_PACKAGES = new Set([
  "react-markdown",
  "unified",
  "trough",
  "bail",
  "is-plain-obj",
  "extend",
  "devlop",
  "trim-lines",
  "decode-named-character-reference",
  "property-information",
  "html-url-attributes",
  "comma-separated-tokens",
  "space-separated-tokens",
  "inline-style-parser",
  "style-to-object",
  "zwitch",
  "ccount",
  "longest-streak",
  "markdown-table",
  "@ungap/structured-clone",
]);

const MARKDOWN_PREFIXES = [
  "remark-",
  "rehype-",
  "micromark",
  "mdast-",
  "hast-",
  "unist-",
  "vfile",
  "estree-",
  "character-entities",
];

function getNodeModulePackage(id: string): string | null {
  const normalized = id.replace(/\\/g, "/");
  const marker = "/node_modules/";
  const idx = normalized.lastIndexOf(marker);
  if (idx === -1) return null;
  const rest = normalized.slice(idx + marker.length);
  const parts = rest.split("/");
  if (parts[0]?.startsWith("@") && parts.length >= 2) {
    return `${parts[0]}/${parts[1]}`;
  }
  return parts[0] ?? null;
}

function resolveManualChunk(id: string): string | undefined {
  const pkg = getNodeModulePackage(id);
  if (!pkg) return undefined;

  if (REACT_PACKAGES.has(pkg)) return "vendor-react";
  if (pkg === "lucide-react") return "vendor-icons";
  if (RECHARTS_PACKAGES.has(pkg)) return "vendor-recharts";
  if (pkg === "lodash" || pkg.startsWith("d3-") || pkg === "internmap") {
    return "vendor-chart-utils";
  }
  if (
    MARKDOWN_EXACT_PACKAGES.has(pkg) ||
    MARKDOWN_PREFIXES.some((prefix) => pkg.startsWith(prefix))
  ) {
    return "vendor-markdown";
  }
  return undefined;
}

const apiProxyTarget = process.env.VITE_API_PROXY_TARGET || "http://127.0.0.1:8000";

export default defineConfig({
  plugins: [
    react(),
    tailwindcss(),
    {
      name: "app-version",
      transformIndexHtml: (html) => html.replaceAll("__APP_VERSION__", appVersion),
    },
  ],
  define: {
    __APP_VERSION__: JSON.stringify(appVersion),
  },
  build: {
    rollupOptions: {
      output: {
        manualChunks: resolveManualChunk,
      },
    },
  },
  server: {
    port: 5173,
    proxy: {
      "/api": {
        target: apiProxyTarget,
        changeOrigin: true,
      },
    },
  },
  preview: {
    proxy: {
      "/api": {
        target: apiProxyTarget,
        changeOrigin: true,
      },
    },
  },
});
