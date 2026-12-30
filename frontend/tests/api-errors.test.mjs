// Run with node --test tests/api-errors.test.mjs (Node 22.18+).
import assert from "node:assert/strict";
import test from "node:test";
import {
  ApiClientError, auditMetadata, sanitizeApiError, sanitizeAuditPath, sanitizeCaughtError,
} from "../src/api.ts";

const privatePaths = [
  "/Volumes/Private/demo.json", "/data/private/demo.json", "/異常 目錄/demo.json",
  "/mnt/team share/demo.json", "C:\\Users\\Private Folder\\demo.json",
  "\\\\server\\private\\demo.json", "file:///private/demo.json",
];

test("only recognized repository suffixes survive path normalization", () => {
  for (const path of [...privatePaths, "docs/audit/..", "artifacts/.", "artifacts/../demo.json"]) {
    assert.equal(sanitizeAuditPath(path), null);
    assert.equal(auditMetadata(path), "—");
  }
  assert.equal(sanitizeAuditPath("/Volumes/team share/docs/audit/fixture.json"), "docs/audit/fixture.json");
  assert.equal(sanitizeAuditPath("D:\\private\\artifacts\\ok.json"), "artifacts/ok.json");
  assert.equal(auditMetadata("frozen_docs_audit"), "frozen_docs_audit");
});

test("JSON, HTML, untrusted exceptions and error serialization cannot echo server paths", () => {
  for (const lang of ["en", "zh-CN", "zh-TW"]) {
    for (const path of privatePaths) {
      for (const body of [JSON.stringify({ detail: "Missing " + path }), "<pre>" + path + "</pre>", path]) {
        const error = new ApiClientError(500, body, lang);
        assert.equal(error.message, sanitizeApiError(500, "", lang));
        assert.equal(sanitizeCaughtError(error, lang), error.message);
        assert.doesNotMatch(JSON.stringify(error), /demo/);
      }
      assert.equal(sanitizeCaughtError(new Error(path), lang), sanitizeApiError(null, "", lang));
    }
  }
});

test("known validation categories retain localized guidance without backend values", () => {
  const body = JSON.stringify({ detail: "Missing required columns: SECRET /data/demo.json" });
  assert.equal(sanitizeApiError(422, body, "zh-TW"), "HTTP 422: CSV 缺少必填欄位");
  assert.equal(sanitizeApiError(400, body, "zh-CN"), "HTTP 400: CSV 缺少必填列");
  assert.match(sanitizeApiError(400, '{"detail":"Uploaded CSV contains zero rows."}'), /no valid order rows/);
});

test("Japanese and Spanish CSV errors retain localized guidance without leaking input", () => {
  const body = JSON.stringify({ detail: "Missing required columns: SECRET /data/demo.json" });
  assert.equal(sanitizeApiError(422, body, "ja"), "HTTP 422: CSV の必須列がありません");
  assert.equal(sanitizeApiError(422, body, "es"), "HTTP 422: Faltan columnas del CSV");
});
