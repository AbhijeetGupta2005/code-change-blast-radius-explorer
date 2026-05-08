export * as helpers from "../lib/barrel";
import dynamicModule from "../lib/dynamic" with { type: "module" };

const resolved = require.resolve("../lib/runtime");

async function loadWithOptions() {
  return import("../lib/with-options", {
    with: { type: "module" },
  });
}

void helpers;
void dynamicModule;
void resolved;
void loadWithOptions;
