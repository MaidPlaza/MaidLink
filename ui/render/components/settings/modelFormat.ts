export const fmtK = (n?: number) => `${Math.round((n || 0) / 1024)}k`;
export const fmtTok = (n?: number) => `${Math.round((n || 0) / 1000)}k`;
export const fmtGB = (n?: number) => `${((n || 0) / 1024 ** 3).toFixed(1)} ГБ`;
export const fmtGiB = (mib?: number) => `${((mib || 0) / 1024).toFixed(1)} ГБ`;
export const shortModel = (label?: string) => String(label || "").replace(/\s*\(.*\)\s*$/, "");
