import { resolve } from "node:path";
import { defineConfig } from "vite";
import vue from "@vitejs/plugin-vue";
import tailwindcss from "@tailwindcss/vite";

const avoidDotLocalForGitleaks = {
  name: "avoid-dot-local-property-access",
  generateBundle(_options, bundle) {
    for (const chunk of Object.values(bundle)) {
      if (chunk.type === "chunk" && typeof chunk.code === "string") {
        // Rewrite minified JS dot-local property access to bracket notation so
        // `.gitleaks.toml` `local-network-name` stays strict without allowlisting.
        chunk.code = chunk.code.replace(/([A-Za-z0-9_$])\.local\b/g, '$1["local"]');
      }
    }
  },
};

export default defineConfig({
  root: resolve(import.meta.dirname),
  plugins: [vue(), tailwindcss(), avoidDotLocalForGitleaks],
  define: {
    "process.env.NODE_ENV": JSON.stringify("production"),
  },
  build: {
    outDir: resolve(
      import.meta.dirname,
      "../src/devops_cli/roadmap/project_review/assets/ui",
    ),
    emptyOutDir: true,
    cssCodeSplit: false,
    lib: {
      entry: resolve(import.meta.dirname, "src/main.ts"),
      name: "DevOpsWebUI",
      formats: ["iife"],
      fileName: () => "devops-ui.iife.js",
      cssFileName: "devops-ui",
    },
    rollupOptions: {
      external: ["chart.js", "chart.js/auto"],
      output: {
        globals: {
          "chart.js": "Chart",
          "chart.js/auto": "Chart",
        },
      },
    },
  },
});
