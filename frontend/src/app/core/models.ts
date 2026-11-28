// Contratos con la API de FastAPI (backend/app/api). Solo códigos de alumno viajan a Gemini;
// los nombres llegan al navegador únicamente para que el docente los vea.

export type Category = 'entendio' | 'en_proceso' | 'en_deficit' | 'sin_datos';
export type Confidence = 'Alta' | 'Media' | 'Baja' | 'Sin datos';

export interface SessionState {
  step: number; // 1..6, 7 = cerrada
  max_step: number;
  blocked_reason: string | null;
  approvals: Record<string, string>;
  status_label: string;
  waiting_approval: boolean;
  message: string;
  counts: { sheets: number; pending: number; doubtful: number; unassigned: number };
  step_dates: Record<string, string>;
}

export interface SessionSummaryItem {
  id: number;
  topic: string;
  exam_date: string | null;
  state: SessionState;
}

export interface Classroom {
  id: number;
  code: string;
  name: string;
  course: string;
  shift: string;
  students: number;
  sessions: SessionSummaryItem[];
}

export interface Skill {
  code: string;
  name: string;
}

export interface UploadInfo {
  id: number;
  kind: 'exam' | 'key' | 'session_pdf' | 'followup';
  filename: string;
  pages: number;
  group_id: number | null;
}

export interface SessionDetail {
  id: number;
  topic: string;
  exam_date: string | null;
  classroom: { id: number; name: string; course: string; students: number; shift: string };
  state: SessionState;
  skills: Skill[];
  questions: { number: number; prompt: string; answer: string; skill_code: string; weight: number }[];
  uploads: UploadInfo[];
  exact_fractions: boolean;
  skipped_reinforcement: boolean;
  gemini_configured: boolean;
}

export interface ResponseRow {
  question_number: number;
  observed_answer: string | null;
  observed_procedure: string | null;
  evidence_status: string;
  confidence: Confidence;
  procedure_type: string | null;
  teacher_answer: string | null;
  teacher_procedure_type: string | null;
  final_answer: string | null;
  item_approved: boolean;
}

export interface Sheet {
  id: number;
  student_code: string | null;
  student_name: string | null;
  assigned_by: string;
  status: 'pending' | 'read' | 'sin_datos' | 'rejected';
  missing_reason: string | null;
  confidence: Confidence | null;
  quality: { ok: boolean; reasons: string[] } | null;
  page: number | null;
  upload: string | null;
  has_image: boolean;
  source: string;
  responses: ResponseRow[];
}

export interface SheetsResponse {
  sheets: Sheet[];
  error_types: Record<string, string>;
  missing_reasons: Record<string, string>;
}

export interface Member {
  code: string;
  short_name: string;
  name: string;
  score: number | null;
  category: Category;
}

export interface Group {
  id: number;
  index: number;
  name: string;
  category: Category;
  reason_skill: string | null;
  members: Member[];
  avg: number | null;
}

export interface NoGroupMember extends Member {
  sheet_id: number | null;
  missing_reason: string;
  missing_label: string;
  action: string;
}

export interface GroupsResponse {
  groups: Group[];
  no_group: NoGroupMember[];
  approved: boolean;
  evaluated: number;
  passed: number;
}

export interface ScheduleGroupResult {
  group_id: number;
  teacher_minutes: number;
  autonomous_minutes: number;
  start: number;
  reasons: string[];
  name?: string;
  index?: number;
  category?: Category;
  autonomous_activity?: string;
}

export interface Plan {
  id: number;
  label: string;
  class_date: string | null;
  status: 'OPTIMAL' | 'FEASIBLE' | 'INFEASIBLE' | 'UNKNOWN' | 'MODEL_INVALID';
  valid: boolean;
  request: { duration_minutes: number; closing_minutes: number; priority_mode: string; groups: { group_id: number; min_minutes: number; size: number; gap: number }[] };
  result: {
    status: string;
    groups: ScheduleGroupResult[];
    blocks: { group_id: number; start: number; end: number; kind: 'docente' | 'autonomo' | 'cierre' }[];
    checks: { name: string; ok: boolean; detail: string }[];
    warnings: string[];
    conflict: string | null;
  };
  created_at: string;
}

export interface TimelineItem {
  date: string | null;
  title: string;
  tag: string;
  state: 'done' | 'cur' | 'next';
}

export interface MaterialItem {
  text: string;
  answer: string | null;
  source_chunk_id: string | null;
  verified: boolean | null;
  page: number | null;
  document: string | null;
}

export interface MaterialContent {
  title: string;
  items: MaterialItem[];
  key_ideas: string[];
  alt_text: string | null;
  audio_script: string | null;
}

export interface Material {
  id: number;
  kind: string;
  label: string;
  version: number;
  parent_id: number | null;
  group_id: number | null;
  audience: string;
  content: MaterialContent;
  warnings: string[];
  accessible: boolean;
  origin: 'gemini' | 'manual' | 'demo_dataset';
  status: 'draft' | 'approved';
  created_at: string;
  downloads: { format: string; title: string; sub: string }[];
}

export interface FollowupResultRow {
  code: string;
  name: string;
  before: number | null;
  now: number | null;
  delta: number | null;
  category: Category;
  suggestion: string;
}

export interface FollowupGroup {
  id: number;
  index: number;
  name: string;
  category: Category;
  members: number;
  sheets: number;
  reading_approved: boolean;
  results_approved: boolean;
  blockers: string[];
  results: { rows: FollowupResultRow[]; avg_before: number | null; avg_now: number | null; paired: number } | null;
}

export interface AgentEvent {
  at: string;
  tool: string;
  status: string;
  detail: string;
  sources: string[];
  latency_ms: number | null;
  via: 'function_calling' | 'backend';
}

export interface Kpi {
  key: string;
  title: string;
  num: number | null;
  den: number | null;
  value: string;
  definition: string;
}

export interface StudentRow {
  code: string;
  name: string;
  group_id: number | null;
  group_index: number | null;
  group_name: string | null;
  before: number | null;
  now: number | null;
  delta: number | null;
  category: Category;
  category_label: string;
  skills_before: Record<string, number>;
  skills_now: Record<string, number> | null;
  feedback: string;
}

export interface SkillRow {
  skill_id: string;
  name: string;
  evaluated: number;
  mastery_before: number;
  mastery_now: number | null;
  pct_before: number | null;
  pct_now: number | null;
  gain_pp: number | null;
  need_now: number | null;
  top_error: string | null;
  top_error_n: number;
  top_error_den: number;
}

export interface Summary {
  session_id: number;
  ready: boolean;
  message?: string;
  topic?: string;
  classroom?: string;
  registered: number;
  threshold: number;
  threshold_version: string;
  has_followup?: boolean;
  paired?: number;
  kpis?: Kpi[];
  distribution?: Record<Category, number>;
  students?: StudentRow[];
  skills?: SkillRow[];
  groups?: { id: number; index: number; name: string }[];
  skill_names?: Record<string, string>;
}

export interface CourseRow {
  classroom: string;
  topic: string;
  registered: number;
  evaluated: number;
  paired: number;
  mastery_before: number;
  mastery_now: number | null;
  below: number;
  overcome: number | null;
  session_id: number;
}

export interface Exam {
  id: number;
  classroom_id: number;
  classroom: string;
  session_id: number | null;
  topic: string;
  kind: 'diagnostico' | 'seguimiento' | 'rezagados';
  kind_label: string;
  audience: string;
  difficulty: string;
  content: MaterialContent;
  warnings: string[];
  status: 'Borrador' | 'Aprobado' | 'Aplicado';
  origin: string;
  created_at: string;
}

export interface ExamLog {
  title: string;
  detail: string;
  status: string;
}

export const CATEGORY_LABEL: Record<Category, string> = {
  entendio: 'Entendió',
  en_proceso: 'En proceso',
  en_deficit: 'En déficit',
  sin_datos: 'Sin datos',
};

export const GROUP_COLORS = ['#A33A24', '#8A5300', '#0B6B5D', '#3D4DB0'];
