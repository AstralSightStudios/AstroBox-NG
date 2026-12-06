#!/usr/bin/env node
/**
 * Lightweight i18n verification script for AstroBox-NG.
 *
 * Usage:
 *   node scripts/check-i18n.mjs
 *
 * Checks:
 *   1. en_US.json and ja.json have zero missing keys compared to zh_CN.json.
 *   2. All {:1}, {:2}, ... placeholders in en_US.json and ja.json match zh_CN.json.
 *   3. en_US.json contains zero stray CJK characters.
 *
 * Exit code: 0 on pass, 1 on failure.
 */
import fs from "node:fs";
import path from "node:path";

const scriptDir =
  import.meta.dirname ??
  path.dirname(decodeURIComponent(new URL(import.meta.url).pathname));
const rootDir = path.resolve(scriptDir, "..");
const i18nDir = path.join(rootDir, "web", "src", "i18n");

const BASE_LOCALE = "zh_CN";
const TARGET_LOCALES = ["en_US", "ja"];

const PLACEHOLDER_RE = /\{:\d+\}/g;
const CJK_RE =
  /[\u3000-\u303F\u3040-\u309F\u30A0-\u30FF\u3400-\u4DBF\u4E00-\u9FFF\uF900-\uFAFF\uFF00-\uFFEF]/;

function loadLocale(locale) {
  const filePath = path.join(i18nDir, `${locale}.json`);
  const raw = fs.readFileSync(filePath, "utf8");
  return JSON.parse(raw);
}

function flatten(obj, prefix = "", out = new Map()) {
  if (obj === null || typeof obj !== "object" || Array.isArray(obj)) {
    out.set(prefix, obj);
    return out;
  }
  for (const [k, v] of Object.entries(obj)) {
    const key = prefix ? `${prefix}.${k}` : k;
    flatten(v, key, out);
  }
  return out;
}

function extractPlaceholders(value) {
  if (typeof value === "string") {
    return [...new Set(value.match(PLACEHOLDER_RE) ?? [])].sort();
  }
  if (Array.isArray(value)) {
    const set = new Set();
    for (const item of value) {
      if (typeof item === "string") {
        for (const m of item.match(PLACEHOLDER_RE) ?? []) {
          set.add(m);
        }
      }
    }
    return [...set].sort();
  }
  return [];
}

function hasCjk(value) {
  if (typeof value === "string") {
    return CJK_RE.test(value);
  }
  if (Array.isArray(value)) {
    return value.some((item) => typeof item === "string" && CJK_RE.test(item));
  }
  return false;
}

function main() {
  const baseData = flatten(loadLocale(BASE_LOCALE));
  const errors = [];
  const stats = {};

  for (const locale of TARGET_LOCALES) {
    const targetData = flatten(loadLocale(locale));
    const missingKeys = [];
    const placeholderMismatches = [];

    for (const [key, baseValue] of baseData.entries()) {
      if (!targetData.has(key)) {
        missingKeys.push(key);
        continue;
      }

      const targetValue = targetData.get(key);
      const basePh = extractPlaceholders(baseValue).join(", ");
      const targetPh = extractPlaceholders(targetValue).join(", ");
      if (basePh !== targetPh) {
        placeholderMismatches.push({
          key,
          expected: basePh || "(none)",
          actual: targetPh || "(none)",
        });
      }
    }

    const cjkLeaks = [];
    if (locale === "en_US") {
      for (const [key, value] of targetData.entries()) {
        if (hasCjk(value)) {
          cjkLeaks.push(key);
        }
      }
    }

    stats[locale] = {
      total: targetData.size,
      missing: missingKeys.length,
      placeholderMismatches: placeholderMismatches.length,
      cjkLeaks: cjkLeaks.length,
    };

    if (missingKeys.length > 0) {
      errors.push(
        `[${locale}] Missing ${missingKeys.length} key(s) compared to ${BASE_LOCALE}.json:\n` +
          missingKeys
            .slice(0, 30)
            .map((k) => `  - ${k}`)
            .join("\n") +
          (missingKeys.length > 30
            ? `\n  ... and ${missingKeys.length - 30} more`
            : "")
      );
    }

    if (placeholderMismatches.length > 0) {
      errors.push(
        `[${locale}] ${placeholderMismatches.length} placeholder mismatch(es):\n` +
          placeholderMismatches
            .slice(0, 30)
            .map(
              (m) =>
                `  - ${m.key}: expected [${m.expected}], got [${m.actual}]`
            )
            .join("\n") +
          (placeholderMismatches.length > 30
            ? `\n  ... and ${placeholderMismatches.length - 30} more`
            : "")
      );
    }

    if (cjkLeaks.length > 0) {
      errors.push(
        `[${locale}] Found stray CJK characters in ${cjkLeaks.length} key(s):\n` +
          cjkLeaks
            .slice(0, 30)
            .map((k) => `  - ${k}`)
            .join("\n") +
          (cjkLeaks.length > 30
            ? `\n  ... and ${cjkLeaks.length - 30} more`
            : "")
      );
    }
  }

  console.log(`i18n check (base: ${BASE_LOCALE}.json, ${baseData.size} keys)`);
  for (const locale of TARGET_LOCALES) {
    const s = stats[locale];
    const extra = locale === "en_US" ? `, cjkLeaks=${s.cjkLeaks}` : "";
    console.log(
      `  ${locale}.json: keys=${s.total}, missing=${s.missing}, placeholderMismatches=${s.placeholderMismatches}${extra}`
    );
  }

  if (errors.length > 0) {
    console.error("\nFAILED:");
    for (const err of errors) {
      console.error("\n" + err);
    }
    process.exit(1);
  }

  console.log("\nPASS: All i18n checks passed.");
}

main();
