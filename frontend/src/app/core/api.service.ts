import { HttpClient, HttpErrorResponse } from '@angular/common/http';
import { Injectable, inject } from '@angular/core';
import { firstValueFrom } from 'rxjs';
import {
  AgentEvent, Classroom, CourseRow, Exam, ExamLog, FollowupGroup, GroupsResponse, Material, MaterialContent, Plan,
  SessionDetail, Sheet, SheetsResponse, StudentRow, Summary, TimelineItem,
} from './models';

export const API = '/api';

/** Mensaje legible de un error de la API (incluye la lista de bloqueos si viene). */
export function apiError(e: unknown): { message: string; blockers: string[] } {
  if (e instanceof HttpErrorResponse) {
    const d = e.error?.detail;
    if (typeof d === 'string') return { message: d, blockers: [] };
    if (d && typeof d === 'object') return { message: d.message ?? 'Error', blockers: d.blockers ?? [] };
    if (e.status === 0) return { message: 'No hay conexión con el servidor de AulaPlan (¿está corriendo el backend?).', blockers: [] };
    return { message: `Error ${e.status}`, blockers: [] };
  }
  return { message: String(e), blockers: [] };
}

@Injectable({ providedIn: 'root' })
export class ApiService {
  private http = inject(HttpClient);

  private get<T>(url: string, params?: Record<string, string | number>) {
    return firstValueFrom(this.http.get<T>(API + url, { params }));
  }
  private post<T>(url: string, body: unknown = {}) {
    return firstValueFrom(this.http.post<T>(API + url, body));
  }
  private put<T>(url: string, body: unknown) {
    return firstValueFrom(this.http.put<T>(API + url, body));
  }
  private patch<T>(url: string, body: unknown) {
    return firstValueFrom(this.http.patch<T>(API + url, body));
  }
  private del<T>(url: string) {
    return firstValueFrom(this.http.delete<T>(API + url));
  }

  health() { return this.get<{ gemini_configured: boolean; gemini_model: string; agent_mode: string; ortools: boolean }>('/health'); }
  classrooms() { return this.get<Classroom[]>('/classrooms'); }
  students(cid: number) { return this.get<{ code: string; name: string }[]>(`/classrooms/${cid}/students`); }
  createClassroom(body: unknown) { return this.post<Classroom>('/classrooms', body); }
  createSession(cid: number, body: unknown) { return this.post<SessionDetail>(`/classrooms/${cid}/sessions`, body); }

  session(id: number) { return this.get<SessionDetail>(`/sessions/${id}`); }
  patchSession(id: number, body: { topic?: string; exam_date?: string }) { return this.patch<SessionDetail>(`/sessions/${id}`, body); }
  upload(id: number, kind: string, files: File[], groupId?: number) {
    const fd = new FormData();
    fd.append('kind', kind);
    if (groupId != null) fd.append('group_id', String(groupId));
    files.forEach((f) => fd.append('files', f, f.name));
    return this.post<{ uploads: Record<string, unknown>[]; session: SessionDetail }>(`/sessions/${id}/uploads`, fd);
  }
  putKey(id: number, questions: { number: number; answer: string; skill_code: string; prompt: string }[]) {
    return this.put<SessionDetail>(`/sessions/${id}/key`, { questions });
  }
  sheets(id: number, assessment = 'baseline', groupId?: number) {
    const p: Record<string, string | number> = { assessment };
    if (groupId != null) p['group_id'] = groupId;
    return this.get<SheetsResponse>(`/sessions/${id}/sheets`, p);
  }
  patchSheet(sheetId: number, body: { student_code?: string; sin_datos?: boolean; missing_reason?: string }) {
    return this.patch<Sheet>(`/sheets/${sheetId}`, body);
  }
  editResponses(sheetId: number, body: { question_number: number; answer?: string; procedure_type?: string; item_approved?: boolean }[]) {
    return this.put<Sheet>(`/sheets/${sheetId}/responses`, body);
  }
  sheetImageUrl(sheetId: number) { return `${API}/sheets/${sheetId}/image`; }
  read(id: number, assessment = 'baseline') { return this.post<{ read: number; errors: unknown[] }>(`/sessions/${id}/read`, { assessment }); }
  approve(id: number, kind: string) { return this.post<SessionDetail>(`/sessions/${id}/approvals/${kind}`); }
  undo(id: number, kind: string) { return this.del<{ undone: string[]; session: SessionDetail }>(`/sessions/${id}/approvals/${encodeURIComponent(kind)}`); }
  skip(id: number) { return this.post<SessionDetail>(`/sessions/${id}/skip-reinforcement`); }
  unskip(id: number) { return this.del<SessionDetail>(`/sessions/${id}/skip-reinforcement`); }
  events(id: number) { return this.get<AgentEvent[]>(`/sessions/${id}/events`); }

  groups(id: number) { return this.get<GroupsResponse>(`/sessions/${id}/groups`); }
  repropose(id: number) { return this.post<GroupsResponse>(`/sessions/${id}/groups/propose`); }
  saveGroups(id: number, groups: { id: number; name: string; members: string[] }[]) {
    return this.put<GroupsResponse>(`/sessions/${id}/groups`, { groups });
  }

  plans(id: number) { return this.get<{ plans: Plan[]; timeline: TimelineItem[] }>(`/sessions/${id}/plans`); }
  createPlan(id: number, body: unknown) { return this.post<Plan>(`/sessions/${id}/plans`, body); }
  agentPlan(id: number, body: unknown) {
    return this.post<{ message: string; needs_authorization: boolean; plan: Plan | null }>(`/sessions/${id}/agent/plan`, body);
  }

  materials(id: number) { return this.get<Material[]>(`/sessions/${id}/materials`); }
  generateMaterial(id: number, body: unknown) { return this.post<Material>(`/sessions/${id}/materials`, body); }
  editMaterial(mid: number, content: MaterialContent) { return this.patch<Material>(`/materials/${mid}`, { content }); }
  approveMaterial(mid: number) { return this.post<Material>(`/materials/${mid}/approve`); }
  unapproveMaterial(mid: number) { return this.del<Material>(`/materials/${mid}/approve`); }
  materialDownloadUrl(mid: number, format: string) { return `${API}/materials/${mid}/download?format=${format}`; }

  followup(id: number) { return this.get<{ groups: FollowupGroup[]; closed: boolean }>(`/sessions/${id}/followup`); }
  approveHigh(id: number, gid: number) { return this.post<{ approved_items: number }>(`/sessions/${id}/followup/${gid}/approve-high`); }
  approveFollowupReading(id: number, gid: number) { return this.post<{ groups: FollowupGroup[] }>(`/sessions/${id}/followup/${gid}/approve-reading`); }
  approveFollowupResults(id: number, gid: number) { return this.post<{ groups: FollowupGroup[] }>(`/sessions/${id}/followup/${gid}/approve-results`); }
  newCycle(id: number) { return this.post<SessionDetail>(`/sessions/${id}/new-cycle`); }

  summary(id: number) { return this.get<Summary>(`/sessions/${id}/summary`); }
  diagnosis(id: number) { return this.get<{ students: StudentRow[] }>(`/sessions/${id}/diagnosis`); }
  courses() { return this.get<{ rows: CourseRow[]; total: Record<string, number> | null }>('/summary/courses'); }
  exportUrl(id: number) { return `${API}/sessions/${id}/export.csv`; }

  exams(classroomId?: number) { return this.get<Exam[]>('/exams', classroomId ? { classroom_id: classroomId } : undefined); }
  documents(cid: number) { return this.get<{ filename: string; pages: number }[]>(`/classrooms/${cid}/documents`); }
  generateExam(body: unknown) { return this.post<{ exam: Exam | null; log: ExamLog[] }>('/exams/generate', body); }
  editExam(eid: number, content: MaterialContent) { return this.patch<Exam>(`/exams/${eid}`, { content }); }
  approveExam(eid: number) { return this.post<Exam>(`/exams/${eid}/approve`); }
  unapproveExam(eid: number) { return this.del<Exam>(`/exams/${eid}/approve`); }
  duplicateExam(eid: number) { return this.post<Exam>(`/exams/${eid}/duplicate`); }
  examDownloadUrl(eid: number, format: string) { return `${API}/exams/${eid}/download?format=${format}`; }
}
