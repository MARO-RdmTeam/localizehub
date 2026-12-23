import { API_URL, getToken } from "@/lib/api";
import type { UploadedFile } from "@/lib/types";

export const SUPPORTED_LABELS: Record<string, string> = {
  json: "JSON",
  csv: "CSV",
  txt: "TXT",
  po: "PO",
  yaml: "YAML",
  xliff: "XLIFF",
  resx: "RESX",
  xml: "XML",
};

/** Upload one localization file. Throws Error with a clear message on failure. */
export async function uploadOne(projectId: string, file: File): Promise<UploadedFile> {
  const form = new FormData();
  form.append("file", file, file.name);
  const token = getToken();
  let resp: Response;
  try {
    resp = await fetch(`${API_URL}/api/projects/${projectId}/files`, {
      method: "POST",
      headers: token ? { Authorization: `Bearer ${token}` } : undefined,
      body: form,
    });
  } catch {
    throw new Error("Cannot reach the API. Check that the backend is running.");
  }
  let data: unknown = null;
  try {
    data = await resp.json();
  } catch {
    data = null;
  }
  if (!resp.ok) {
    let message = `Upload failed (${resp.status})`;
    if (data && typeof data === "object" && "detail" in data) {
      const detail = (data as { detail: unknown }).detail;
      if (typeof detail === "string") message = detail;
      else if (detail && typeof detail === "object" && "message" in detail) message = String((detail as { message: unknown }).message);
      else if (Array.isArray(detail) && detail[0]?.msg) message = String(detail[0].msg);
    }
    throw new Error(message);
  }
  return data as UploadedFile;
}
