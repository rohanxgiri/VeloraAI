import { spawnSync } from "node:child_process";
import { readFile, writeFile } from "node:fs/promises";
import { fileURLToPath } from "node:url";
import openapiTS, { astToString } from "openapi-typescript";

const root = fileURLToPath(new URL("../../", import.meta.url));
const python = process.env.VELORA_PYTHON || fileURLToPath(
  new URL(process.platform === "win32" ? "../../.venv/Scripts/python.exe" : "../../.venv/bin/python", import.meta.url),
);
const schema = spawnSync(python, ["-c", "import json; from velora.api import app; print(json.dumps(app.openapi()))"], {
  cwd: root,
  encoding: "utf8",
  maxBuffer: 4 * 1024 * 1024,
});
if (schema.status !== 0) {
  throw new Error(schema.stderr || schema.error?.message || "Cannot load FastAPI OpenAPI.");
}
const output = "// Generated from velora.api.app.openapi(). Run pnpm api:generate.\n" +
  astToString(await openapiTS(JSON.parse(schema.stdout)));
const target = new URL("../src/api/schema.ts", import.meta.url);
if (process.argv.includes("--check")) {
  if ((await readFile(target, "utf8")).replaceAll("\r\n", "\n") !== output) {
    throw new Error("OpenAPI types are out of date. Run pnpm api:generate.");
  }
} else {
  await writeFile(target, output);
}
