import { readFileSync } from "node:fs";
import { compose } from "./motion.mjs";

try {
  const { scenes, words } = JSON.parse(readFileSync(0, "utf8"));
  process.stdout.write(JSON.stringify(scenes.map(s => compose({ ...s, words }))));
} catch (err) {
  console.error(err.message);
  process.exitCode = 1;
}
