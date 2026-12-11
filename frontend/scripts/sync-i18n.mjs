import { readFileSync, writeFileSync, readdirSync, existsSync } from "fs";
import { join, dirname } from "path";
import { fileURLToPath } from "url";

const __dirname = dirname(fileURLToPath(import.meta.url));
const messagesDir = join(__dirname, "..", "messages");

function deepMerge(target, source) {
  const result = { ...target };
  for (const key of Object.keys(source)) {
    const targetVal = result[key];
    const sourceVal = source[key];
    if (
      targetVal &&
      typeof targetVal === "object" &&
      !Array.isArray(targetVal) &&
      sourceVal &&
      typeof sourceVal === "object" &&
      !Array.isArray(sourceVal)
    ) {
      result[key] = deepMerge(targetVal, sourceVal);
    } else {
      result[key] = sourceVal;
    }
  }
  return result;
}

const locales = ["zh-CN", "en"];

for (const locale of locales) {
  const singleFilePath = join(messagesDir, `${locale}.json`);
  const localeSubDir = join(messagesDir, locale);

  let single = {};
  if (existsSync(singleFilePath)) {
    try {
      single = JSON.parse(readFileSync(singleFilePath, "utf-8"));
    } catch {
      single = {};
    }
  }

  // Record which split file currently owns each root namespace
  const nsToFile = new Map();
  const splitFileMap = new Map();

  if (existsSync(localeSubDir)) {
    const files = readdirSync(localeSubDir).filter((f) => f.endsWith(".json")).sort();
    for (const file of files) {
      const fullPath = join(localeSubDir, file);
      try {
        const content = JSON.parse(readFileSync(fullPath, "utf-8"));
        splitFileMap.set(file, content);
        for (const rootKey of Object.keys(content)) {
          if (!nsToFile.has(rootKey)) {
            nsToFile.set(rootKey, file);
          }
        }
        // Single-file catalog is authoritative (per i18n/request.ts), but fill any
        // keys that only existed in split files so nothing is lost.
        single = deepMerge(content, single);
      } catch (err) {
        console.error(`Failed to parse ${fullPath}:`, err);
      }
    }

    // Propagate authoritative single-file catalog back to split files
    const updatedSplit = new Map();
    for (const file of files) {
      updatedSplit.set(file, {});
    }
    if (!updatedSplit.has("other.json")) {
      updatedSplit.set("other.json", {});
    }

    for (const [rootKey, val] of Object.entries(single)) {
      const targetFile = nsToFile.get(rootKey) || "other.json";
      updatedSplit.get(targetFile)[rootKey] = val;
    }

    for (const [file, content] of updatedSplit.entries()) {
      const fullPath = join(localeSubDir, file);
      writeFileSync(fullPath, JSON.stringify(content, null, 2) + "\n", "utf-8");
    }
  }

  writeFileSync(singleFilePath, JSON.stringify(single, null, 2) + "\n", "utf-8");
  console.log(
    `[i18n sync] ✅ Bidirectionally synchronized ${locale}.json (${Object.keys(single).length} root namespaces) and ${splitFileMap.size} split files.`
  );
}
