/**
 * Run with: node app/js/render-utils.test.js
 */
"use strict";

var assert = require("assert");
var fs = require("fs");
var path = require("path");
var vm = require("vm");

var code = fs.readFileSync(path.join(__dirname, "render-utils.js"), "utf8");
var sandbox = { window: {}, globalThis: {} };
vm.runInNewContext(code, sandbox);
var R = sandbox.window.EStandardsRender;

function escapeHtml(str) {
  return String(str || "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;");
}

// normalizeToArray: single string
var single = "Consider the specific fire protection requirements";
var arr = R.normalizeToArray(single);
assert.strictEqual(arr.length, 1, "single string -> one item");
assert.strictEqual(arr[0], single);
assert.notStrictEqual(arr.length, single.length, "must not split by character");

function assertArrayEqual(actual, expected, label) {
  assert.strictEqual(actual.length, expected.length, label || "array length");
  for (var i = 0; i < expected.length; i++) {
    assert.strictEqual(actual[i], expected[i], label || "array item " + i);
  }
}

// normalizeToArray: array
assertArrayEqual(R.normalizeToArray(["item1", "item2"]), ["item1", "item2"]);

// normalizeField: array -> list
var fieldList = R.normalizeField(["item1", "item2"]);
assert.strictEqual(fieldList.mode, "list");
assertArrayEqual(fieldList.items, ["item1", "item2"]);

// semicolon split
assertArrayEqual(R.normalizeToArray("First; Second"), ["First", "Second"]);

// char-split repair (arrays that look like iterated strings)
var chars = "Consider the".split("");
assert.strictEqual(R.normalizeToArray(chars).length, 1);
assert.strictEqual(R.normalizeToArray(chars)[0], "Consider the");
var repaired = R.normalizeField(chars);
assert.strictEqual(repaired.mode, "paragraph");

console.log("All render-utils tests passed.");
