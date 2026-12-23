"""AI translation provider abstraction.

Supported providers:
- openai_compatible: any OpenAI-style /chat/completions endpoint (OpenAI, Groq,
  OpenRouter, Together, Ollama, LM Studio, vLLM ...)
- libretranslate: LibreTranslate (self-hosted or hosted)
- google_cloud: Google Cloud Translation v2

API keys are stored encrypted and are never returned to the frontend.
"""
from __future__ import annotations

import html
import json
import re

import httpx

from ..config import settings

DEFAULT_BASE_URLS = {
    "openai_compatible": "https://api.openai.com/v1",
    "libretranslate": "https://libretranslate.com",
    "google_cloud": "https://translation.googleapis.com",
}
DEFAULT_MODELS = {
    "openai_compatible": "gpt-4o-mini",
    "libretranslate": "",
    "google_cloud": "",
}


class AIProviderError(Exception):
    """A safe, user-facing provider error. Never contains secrets."""


def build_system_prompt(source_lang: str, target_lang: str, options: dict, glossary: list[dict]) -> str:
    tone = options.get("tone") or "neutral"
    formality = options.get("formality") or "neutral"
    style = (options.get("style") or "").strip()
    context_notes = (options.get("context_notes") or "").strip()
    lines = [
        "You are a professional video game localization translator.",
        f"Translate UI strings, dialogue and item text from '{source_lang}' to '{target_lang}'.",
        "",
        "Rules:",
        "1. Preserve the meaning, intent and character voice of the original. Never invent facts that are not in the source.",
        "2. Never translate, remove, reorder or duplicate protected markers written with double brackets, for example ⟦0⟧ or ⟦12⟧. Copy them exactly as they appear.",
        "3. Do not translate technical keys, identifiers, file names or code.",
        "4. Follow the grammar, word order and punctuation rules of the target language.",
        "5. Keep the translation concise enough for game UI. Do not add explanations.",
        f"6. Tone: {tone}. Formality: {formality}.",
    ]
    if style:
        lines.append(f"7. Preferred writing style: {style}")
    if context_notes:
        lines.append(f"8. Game context: {context_notes}")
    if glossary:
        lines.append("")
        lines.append("Glossary (use these translations for the listed terms):")
        for g in glossary:
            lines.append(f"- \"{g['source']}\" => \"{g['target']}\"")
    lines.append("")
    lines.append(
        "Return ONLY a JSON object of the form {\"translations\": [\"...\", \"...\"]} "
        "with exactly one translated string per input item, in the same order. No other text."
    )
    return "\n".join(lines)


def build_user_prompt(items: list[dict]) -> str:
    payload = {
        "strings": [
            {
                "id": i,
                "text": item["text"],
                **({"context": item["context"]} if item.get("context") else {}),
            }
            for i, item in enumerate(items)
        ]
    }
    return json.dumps(payload, ensure_ascii=False)


def _extract_json_object(raw: str) -> dict:
    text = (raw or "").strip()
    if text.startswith("```"):
        text = re.sub(r"^```[a-zA-Z0-9_-]*\s*", "", text)
        text = re.sub(r"\s*```$", "", text)
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        start = text.find("{")
        end = text.rfind("}")
        if start != -1 and end > start:
            try:
                return json.loads(text[start : end + 1])
            except json.JSONDecodeError:
                pass
    raise AIProviderError("The AI provider returned a response that is not valid JSON")


def _post_json(url: str, *, headers: dict | None = None, json_body: dict, params: dict | None = None, timeout: float = 90) -> dict:
    try:
        resp = httpx.post(url, headers=headers, json=json_body, params=params, timeout=timeout)
    except httpx.TimeoutException as exc:
        raise AIProviderError("The AI provider timed out. Try again or translate fewer strings.") from exc
    except httpx.HTTPError as exc:
        raise AIProviderError("Could not connect to the AI provider. Check the provider URL.") from exc
    if resp.status_code in (401, 403):
        raise AIProviderError("The AI provider rejected the API key. Check the provider settings.")
    if resp.status_code == 429:
        raise AIProviderError("The AI provider rate-limited the request. Wait and try again.")
    if resp.status_code >= 400:
        detail = ""
        try:
            err = resp.json()
            detail = str(err.get("error", ""))[:200] if isinstance(err, dict) else ""
        except ValueError:
            detail = ""
        raise AIProviderError(f"The AI provider returned an error (HTTP {resp.status_code}). {detail}".strip())
    try:
        data = resp.json()
    except ValueError as exc:
        raise AIProviderError("The AI provider returned a non-JSON response") from exc
    if not isinstance(data, dict):
        raise AIProviderError("The AI provider returned an unexpected response")
    return data


def _translate_openai(
    base_url: str, api_key: str | None, model: str, items: list[dict],
    source_lang: str, target_lang: str, options: dict, glossary: list[dict],
) -> list[str]:
    url = (base_url or DEFAULT_BASE_URLS["openai_compatible"]).rstrip("/") + "/chat/completions"
    headers = {"Content-Type": "application/json"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    body = {
        "model": model or DEFAULT_MODELS["openai_compatible"],
        "temperature": 0.2,
        "messages": [
            {"role": "system", "content": build_system_prompt(source_lang, target_lang, options, glossary)},
            {"role": "user", "content": build_user_prompt(items)},
        ],
    }
    data = _post_json(url, headers=headers, json_body=body)
    try:
        content = data["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError) as exc:
        raise AIProviderError("The AI provider response is missing the translation content") from exc
    if isinstance(content, list):
        # Some providers return content as a list of parts.
        content = "".join(part.get("text", "") for part in content if isinstance(part, dict))
    parsed = _extract_json_object(content)
    translations = parsed.get("translations")
    if not isinstance(translations, list) or len(translations) != len(items):
        raise AIProviderError("The AI provider returned the wrong number of translations")
    return [str(t) for t in translations]


def _translate_libretranslate(
    base_url: str, api_key: str | None, items: list[dict], source_lang: str, target_lang: str,
) -> list[str]:
    url = (base_url or DEFAULT_BASE_URLS["libretranslate"]).rstrip("/") + "/translate"
    body: dict = {
        "q": [item["text"] for item in items],
        "source": source_lang.split("-")[0],
        "target": target_lang.split("-")[0],
        "format": "text",
    }
    if api_key:
        body["api_key"] = api_key
    data = _post_json(url, json_body=body, timeout=90)
    translated = data.get("translatedText")
    if isinstance(translated, str):
        translated = [translated]
    if not isinstance(translated, list) or len(translated) != len(items):
        raise AIProviderError("LibreTranslate returned an unexpected response")
    return [str(t) for t in translated]


def _google_code(code: str) -> str:
    low = code.lower()
    aliases = {"zh": "zh-CN", "zh-hans": "zh-CN", "zh-hant": "zh-TW", "pt-br": "pt", "nb": "no"}
    return aliases.get(low, code)


def _translate_google(
    base_url: str, api_key: str | None, items: list[dict], source_lang: str, target_lang: str,
) -> list[str]:
    if not api_key:
        raise AIProviderError("Google Cloud Translation needs an API key")
    url = (base_url or DEFAULT_BASE_URLS["google_cloud"]).rstrip("/") + "/language/translate/v2"
    body = {
        "q": [item["text"] for item in items],
        "source": _google_code(source_lang),
        "target": _google_code(target_lang),
        "format": "text",
    }
    data = _post_json(url, json_body=body, params={"key": api_key})
    try:
        translated = [t["translatedText"] for t in data["data"]["translations"]]
    except (KeyError, TypeError) as exc:
        raise AIProviderError("Google Cloud Translation returned an unexpected response") from exc
    if len(translated) != len(items):
        raise AIProviderError("Google Cloud Translation returned the wrong number of translations")
    return [html.unescape(str(t)) for t in translated]


def translate_batch(
    provider_type: str,
    base_url: str,
    model: str,
    api_key: str | None,
    items: list[dict],
    source_lang: str,
    target_lang: str,
    options: dict | None = None,
    glossary: list[dict] | None = None,
) -> list[str]:
    """Translate a batch of protected strings. Returns translations in input order."""
    options = options or {}
    glossary = glossary or []
    if not items:
        return []
    if provider_type == "openai_compatible":
        if not api_key and not base_url and not settings.openai_api_key:
            raise AIProviderError("This provider needs an API key. Add it in Workspace settings.")
        key = api_key or (settings.openai_api_key if (not base_url or "openai.com" in base_url) else None)
        return _translate_openai(base_url, key, model, items, source_lang, target_lang, options, glossary)
    if provider_type == "libretranslate":
        return _translate_libretranslate(base_url, api_key, items, source_lang, target_lang)
    if provider_type == "google_cloud":
        return _translate_google(base_url, api_key, items, source_lang, target_lang)
    raise AIProviderError(f"Unknown provider type: {provider_type}")
