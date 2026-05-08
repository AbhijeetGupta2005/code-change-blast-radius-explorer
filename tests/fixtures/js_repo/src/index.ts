import DefaultThing, {
  helper as renamedHelper,
} from "../lib/helpers";
import type { HelperShape } from "../lib/helpers";
import "../lib/side-effect";
export { widgetFactory } from "../lib/reexport";

const legacyRuntime = require("../lib/runtime");

async function boot(): Promise<void> {
  await import("../lib/dynamic");
  console.log("ignore import('../lib/fake') inside a string");
  // require("../lib/fake")
  /*
    export * from "../lib/fake";
  */
  void legacyRuntime;
  void renamedHelper;
}

export { DefaultThing, boot };
