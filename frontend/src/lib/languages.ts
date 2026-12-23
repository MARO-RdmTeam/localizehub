export type Language = { code: string; name: string; native: string; rtl?: boolean };

export const LANGUAGES: Language[] = [
  { code: "en", name: "English", native: "English" },
  { code: "ar", name: "Arabic", native: "العربية", rtl: true },
  { code: "fr", name: "French", native: "Français" },
  { code: "de", name: "German", native: "Deutsch" },
  { code: "es", name: "Spanish", native: "Español" },
  { code: "es-419", name: "Spanish (Latin America)", native: "Español (Latinoamérica)" },
  { code: "pt", name: "Portuguese", native: "Português" },
  { code: "pt-BR", name: "Portuguese (Brazil)", native: "Português (Brasil)" },
  { code: "it", name: "Italian", native: "Italiano" },
  { code: "ru", name: "Russian", native: "Русский" },
  { code: "ja", name: "Japanese", native: "日本語" },
  { code: "ko", name: "Korean", native: "한국어" },
  { code: "zh", name: "Chinese (Simplified)", native: "简体中文" },
  { code: "zh-TW", name: "Chinese (Traditional)", native: "繁體中文" },
  { code: "tr", name: "Turkish", native: "Türkçe" },
  { code: "pl", name: "Polish", native: "Polski" },
  { code: "nl", name: "Dutch", native: "Nederlands" },
  { code: "sv", name: "Swedish", native: "Svenska" },
  { code: "no", name: "Norwegian", native: "Norsk" },
  { code: "da", name: "Danish", native: "Dansk" },
  { code: "fi", name: "Finnish", native: "Suomi" },
  { code: "cs", name: "Czech", native: "Čeština" },
  { code: "sk", name: "Slovak", native: "Slovenčina" },
  { code: "hu", name: "Hungarian", native: "Magyar" },
  { code: "ro", name: "Romanian", native: "Română" },
  { code: "bg", name: "Bulgarian", native: "Български" },
  { code: "uk", name: "Ukrainian", native: "Українська" },
  { code: "el", name: "Greek", native: "Ελληνικά" },
  { code: "he", name: "Hebrew", native: "עברית", rtl: true },
  { code: "fa", name: "Persian", native: "فارسی", rtl: true },
  { code: "ur", name: "Urdu", native: "اردو", rtl: true },
  { code: "hi", name: "Hindi", native: "हिन्दी" },
  { code: "id", name: "Indonesian", native: "Bahasa Indonesia" },
  { code: "ms", name: "Malay", native: "Bahasa Melayu" },
  { code: "th", name: "Thai", native: "ไทย" },
  { code: "vi", name: "Vietnamese", native: "Tiếng Việt" },
  { code: "fil", name: "Filipino", native: "Filipino" },
  { code: "uk", name: "Ukrainian", native: "Українська" },
].filter((l, i, arr) => arr.findIndex((x) => x.code === l.code) === i);

const RTL_BASE = new Set(["ar", "he", "fa", "ur", "ps", "sd", "ug", "yi", "dv", "ckb"]);

export function isRtlLanguage(code?: string | null): boolean {
  if (!code) return false;
  if (code.toLowerCase().startsWith("ar")) return true;
  return RTL_BASE.has(code.toLowerCase().split("-")[0]);
}

export function languageLabel(code: string): string {
  const found = LANGUAGES.find((l) => l.code.toLowerCase() === code.toLowerCase());
  return found ? `${found.name} (${found.native})` : code.toUpperCase();
}

export function languageName(code: string): string {
  return LANGUAGES.find((l) => l.code.toLowerCase() === code.toLowerCase())?.name ?? code.toUpperCase();
}

export const LANGUAGE_OPTIONS = LANGUAGES;

export const TONE_OPTIONS = ["neutral", "casual", "formal", "dramatic", "humorous", "epic", "military"];
export const FORMALITY_OPTIONS = ["neutral", "informal", "formal", "polite"];
