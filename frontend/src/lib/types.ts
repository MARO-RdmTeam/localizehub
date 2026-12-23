export type User = {
  id: string;
  email: string;
  name: string;
  is_verified: boolean;
  created_at: string;
};

export type PlanLimits = {
  key?: string;
  name?: string;
  price?: number;
  max_projects?: number;
  max_strings_per_project?: number;
  ai_chars_per_month?: number;
  max_languages?: number;
  formats?: string[];
  glossary?: boolean;
  zip_export?: boolean;
  team?: boolean;
  advanced_qa?: boolean;
  max_members?: number;
};

export type WorkspaceSummary = {
  id: string;
  name: string;
  plan: string;
  plan_name: string;
  role: string;
  limits: PlanLimits;
  usage: {
    projects?: number;
    ai_chars_used: number;
    ai_chars_limit: number;
    members?: number;
    max_members?: number;
  };
};

export type MeResponse = { user: User; workspace: WorkspaceSummary };

export type LanguageStats = {
  total: number;
  translated: number;
  untranslated?: number;
  approved?: number;
  in_review?: number;
  ai_draft?: number;
  needs_changes?: number;
  progress: number;
};

export type ProjectLanguage = {
  code: string;
  is_source: boolean;
  tone: string;
  formality: string;
  style: string;
  context_notes: string;
  stats: LanguageStats;
};

export type Project = {
  id: string;
  name: string;
  description: string;
  source_language: string;
  created_at: string;
  updated_at: string;
  total_strings: number;
  files: number;
  languages: ProjectLanguage[];
  metadata_strings?: number;
  duplicate_strings?: number;
  role?: string;
  plan?: string;
  limits?: PlanLimits;
};

export type UploadedFile = {
  id: string;
  project_id: string;
  filename: string;
  format: string;
  format_label: string;
  size_bytes: number;
  encoding: string;
  status: string;
  error_message: string | null;
  string_count: number;
  translatable_count?: number;
  created_at: string;
  warnings?: string[];
  non_translatable_count?: number;
  duplicate_count?: number;
};

export type TranslationInfo = {
  text: string;
  status: TranslationStatus;
  origin: string;
  ai_provider: string | null;
  updated_at: string | null;
};

import type { TranslationStatus } from "./utils";

export type StringItem = {
  id: string;
  key: string;
  file_id?: string;
  file_name?: string | null;
  source_text: string;
  context: string | null;
  comment?: string | null;
  is_duplicate?: boolean;
  order_index?: number;
  translation: TranslationInfo;
};

export type StringsResponse = {
  items: StringItem[];
  total: number;
  page: number;
  page_size: number;
  language_code: string;
  status_counts: Record<string, number>;
};

export type Warning = {
  rule: string;
  severity: string;
  message: string;
  suggestion?: string | null;
};

export type StringDetail = {
  id: string;
  project_id: string;
  file_id: string;
  file_name: string | null;
  key: string;
  source_text: string;
  context: string | null;
  comment: string | null;
  is_duplicate: boolean;
  is_translatable: boolean;
  language_code: string;
  translation: TranslationInfo;
  history: {
    id: string;
    text: string;
    status: string;
    origin: string;
    changed_by: string;
    created_at: string;
  }[];
  glossary_suggestions: {
    id: string;
    source_term: string;
    target_term: string;
    locked: boolean;
    category: string;
    notes: string;
  }[];
  qa_findings: { rule: string; severity: string; message: string; suggestion: string | null }[];
  live_warnings: Warning[];
  direction: {
    source: string;
    target: string;
    target_is_rtl: boolean;
    fonts: { name: string; use: string; license: string }[];
  };
  can_approve: boolean;
};

export type GlossaryEntry = {
  id: string;
  project_id: string;
  source_language: string;
  target_language: string;
  source_term: string;
  target_term: string;
  description: string;
  context: string;
  category: string;
  notes: string;
  locked: boolean;
  created_at: string;
  updated_at: string;
};

export type QAReport = {
  id: string;
  project_id: string;
  language_code: string;
  error_count: number;
  warning_count: number;
  info_count: number;
  total_strings: number;
  translated_count: number;
  created_at: string;
};

export type QAFinding = {
  id: string;
  string_id: string;
  key: string;
  file_id: string;
  source_text: string;
  translation_text: string;
  rule: string;
  severity: string;
  message: string;
  suggestion: string | null;
};

export type QAFindingsResponse = {
  report: QAReport | null;
  items: QAFinding[];
  total: number;
  page: number;
  page_size: number;
  severity_counts: { error: number; warning: number; info: number };
  rule_counts: Record<string, number>;
};

export type Job = {
  id: string;
  project_id: string;
  type: string;
  status: "queued" | "running" | "done" | "failed" | "cancelled";
  total: number;
  done: number;
  failed: number;
  error: string | null;
  params: Record<string, unknown>;
  created_at: string;
  updated_at: string;
  note?: string;
};

export type AIProvider = {
  id: string;
  name: string;
  provider_type: string;
  base_url: string;
  model: string;
  has_api_key: boolean;
  is_default: boolean;
  created_at: string;
};

export type ExportPlan = {
  ok: boolean;
  errors: { language: string | null; filename: string | null; key: string | null; code: string; message: string }[];
  warnings: { language: string | null; filename: string | null; key: string | null; code: string; message: string }[];
  files: { file_id: string; filename: string; format: string; language: string; strings: number; translated: number }[];
  truncated: number;
  zip_available: boolean;
  target_languages: string[];
};

export type Member = {
  user_id: string;
  email: string;
  name: string;
  role: string;
  joined_at: string;
  is_you?: boolean;
};

export type Invite = {
  id: string;
  email: string;
  role: string;
  created_at: string;
  expires_at: string;
  expired: boolean;
};

export type ActivityItem = {
  id: string;
  action: string;
  detail: string;
  project_id: string | null;
  project_name?: string | null;
  user_name: string;
  created_at: string;
};

export type DashboardData = {
  stats: {
    total_projects: number;
    total_strings: number;
    total_target_languages: number;
    completed_translations: number;
    translated_strings: number;
    pending_translations: number;
    ai_chars_used: number;
    ai_chars_limit: number;
  };
  workspace: { id: string; name: string; plan: string; plan_name: string; role: string };
  recent_projects: {
    id: string;
    name: string;
    description: string;
    source_language: string;
    total_strings: number;
    languages: { code: string; progress: number; translated: number; total: number; approved: number }[];
    progress: number;
    updated_at: string;
  }[];
  recent_activity: ActivityItem[];
};

export type PublicPlan = {
  key: string;
  name: string;
  price: number;
  max_projects: number;
  max_strings_per_project: number;
  ai_chars_per_month: number;
  max_languages: number;
  formats: string[];
  glossary: boolean;
  zip_export: boolean;
  team: boolean;
  advanced_qa: boolean;
  max_members: number;
};
