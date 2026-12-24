const path = require("path");
const fs = require("fs");

const FILE_EXT = ["json", "txt", "csv", "md"];
const MAX_EXPORT_BYTES = 1024 * 1024;
const MAX_IMPORT_BYTES = 512 * 1024;
const NAME_RX = /^[\p{L}\p{M}\p{N}_ .()-]{1,60}$/u;

function extOf(name) {
  const i = name.lastIndexOf(".");
  return i > 0 ? name.slice(i + 1).toLowerCase() : "";
}

function addonLabel(p) {
  const n = String((p && p.addonName) || "").replace(/\s+/g, " ").trim().slice(0, 60);
  return n ? `Аддон «${n}»` : "Аддон";
}

function registerAddonFiles({ ipcMain, dialog, app, getWindow }) {
  ipcMain.handle("addon-save-file", async (_e, p) => {
    const name = String((p && p.name) || "");
    const text = p && typeof p.text === "string" ? p.text : null;
    const ext = extOf(name);
    if (!NAME_RX.test(name) || name.startsWith(".") || name.includes("..") || !FILE_EXT.includes(ext)) {
      return { ok: false, error: "имя файла не подходит" };
    }
    if (text === null || Buffer.byteLength(text, "utf8") > MAX_EXPORT_BYTES) {
      return { ok: false, error: "файл слишком большой" };
    }
    const win = getWindow();
    const r = await dialog.showSaveDialog(win || undefined, {
      title: `${addonLabel(p)}: сохранить файл`,
      defaultPath: path.join(app.getPath("documents"), name),
      filters: [{ name: ext.toUpperCase(), extensions: [ext] }],
    });
    if (r.canceled || !r.filePath) return { ok: true, saved: false };
    try {
      await fs.promises.writeFile(r.filePath, text, "utf8");
      return { ok: true, saved: true };
    } catch (e) {
      return { ok: false, error: `не сохранилось: ${e.code || e.message}` };
    }
  });

  ipcMain.handle("addon-open-file", async (_e, p) => {
    const accept = (Array.isArray(p && p.accept) ? p.accept : FILE_EXT)
      .map((x) => String(x).toLowerCase().replace(/^\./, ""))
      .filter((x) => FILE_EXT.includes(x));
    if (!accept.length) return { ok: false, error: "аддон не назвал вид файла" };
    const title = String((p && p.title) || "").replace(/\s+/g, " ").trim().slice(0, 60);
    const win = getWindow();
    const r = await dialog.showOpenDialog(win || undefined, {
      title: `${addonLabel(p)}: ${title || "открыть файл"}`,
      filters: [{ name: accept.map((x) => x.toUpperCase()).join(", "), extensions: accept }],
      properties: ["openFile"],
    });
    if (r.canceled || !r.filePaths.length) return { ok: true, file: null };
    const fp = r.filePaths[0];
    const name = path.basename(fp);
    if (!accept.includes(extOf(name))) return { ok: false, error: "аддон просил файл другого вида" };
    try {
      const st = await fs.promises.stat(fp);
      if (!st.isFile()) return { ok: false, error: "это не файл" };
      if (st.size > MAX_IMPORT_BYTES) return { ok: false, error: "файл больше 512 КБ" };
      let text = await fs.promises.readFile(fp, "utf8");
      if (text.charCodeAt(0) === 0xfeff) text = text.slice(1);
      if (text.includes("\u0000")) return { ok: false, error: "файл не текстовый" };
      return { ok: true, file: { name: name.slice(0, 120), text } };
    } catch (e) {
      return { ok: false, error: `не открылся: ${e.code || e.message}` };
    }
  });
}

module.exports = { registerAddonFiles };
