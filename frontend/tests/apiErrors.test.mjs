import assert from "node:assert/strict";
import {test} from "node:test";
import {apiErrorMessage} from "../src/apiErrors.js";

test("field errors win over a generic detail without duplicating legacy aliases", () => {
  const response = {
    code: "validation_error", detail: "Check request",
    errors: {course: ["1–6"], skills: ["Invalid"]},
    course: ["1–6"], skills: ["Invalid"]
  };
  assert.equal(apiErrorMessage(response, "Fallback", {course: "Course", skills: "Skills"}),
    "Course: 1–6 Skills: Invalid");
});

test("non-field messages and scalar errors are readable", () => {
  assert.equal(apiErrorMessage({code:"validation_error", detail:"Request",
    errors:{non_field_errors:["Missing input"]}}, "Fallback"), "Missing input");
  assert.equal(apiErrorMessage({code:"csrf_failed", detail:"Refresh", errors:{}}, "Fallback"), "Refresh");
});

test("older API shapes and invalid responses remain supported", () => {
  assert.equal(apiErrorMessage({rating:["From 1 to 5"]}, "Fallback", {rating:"Rating"}), "Rating: From 1 to 5");
  assert.equal(apiErrorMessage({detail:["Correction required"]}, "Fallback"), "Correction required");
  assert.equal(apiErrorMessage(null, "Fallback"), "Fallback");
  assert.equal(apiErrorMessage({errors:{rating:{invalid:true}}, code:"validation_error"}, "Fallback"), "Fallback");
});
