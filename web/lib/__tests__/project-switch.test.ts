import assert from "node:assert/strict";
import test from "node:test";

import { projectSwitchTarget } from "../project-switch.ts";

test("redirects detail routes to their project-level list on project switch", () => {
  assert.equal(projectSwitchTarget("/runs/run-123", "proj-b"), "/");
  assert.equal(projectSwitchTarget("/agents/agent-1", "proj-b"), "/agents");
  assert.equal(projectSwitchTarget("/incidents/inc-9", "proj-b"), "/incidents");
  assert.equal(projectSwitchTarget("/dashboard/proj-a", "proj-b"), "/dashboard/proj-b");
  assert.equal(projectSwitchTarget("/dashboard/proj-a/hour", "proj-b"), "/dashboard/proj-b");
});

test("keeps project-level list routes in place when switching projects", () => {
  assert.equal(projectSwitchTarget("/", "proj-b"), null);
  assert.equal(projectSwitchTarget("/agents", "proj-b"), null);
  assert.equal(projectSwitchTarget("/incidents", "proj-b"), null);
  assert.equal(projectSwitchTarget("/scoreboard", "proj-b"), null);
  assert.equal(projectSwitchTarget("/projects", "proj-b"), null);
});
