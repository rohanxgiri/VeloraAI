import { execFileSync } from "node:child_process";
import { fileURLToPath } from "node:url";

export default function setup() {
  execFileSync(process.env.VELORA_PYTHON!, [fileURLToPath(new URL("./seed.py", import.meta.url))],
    { stdio: ["ignore", "inherit", "inherit"] });
}
