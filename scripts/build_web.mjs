import { build } from "esbuild";
import { fileURLToPath } from "node:url";
import { dirname, resolve } from "node:path";

const projectRoot = resolve(dirname(fileURLToPath(import.meta.url)), "..");

await build({
  absWorkingDir: projectRoot,
  entryPoints: ["web/main.jsx"],
  outfile: "web/dist/main.js",
  bundle: true,
  minify: true,
  platform: "browser",
  target: ["es2020"],
  jsx: "automatic",
  sourcemap: false,
});
