import createClient from "openapi-fetch";
import type { components, paths } from "./schema";

export type Client = components["schemas"]["ClientSummary"];
export type Case = components["schemas"]["WorkspaceCase"];
export type CaseDetail = components["schemas"]["CaseDetail"];
export type Activity = components["schemas"]["ActivityItem"];
export type LocalSession = components["schemas"]["WorkspaceSession"];
export type ClientCreate = components["schemas"]["ClientCreate"];
export type CaseCreate = components["schemas"]["CaseCreate"];
export type ProfileUpdate = components["schemas"]["SafeProfileUpdate"];
export type Profile = components["schemas"]["SafeProfile"];

const defaultMessages: Record<number, string> = {
  401: "Your CA access token is missing or invalid.",
  403: "This workspace requires an authorized CA account.",
  404: "This item is unavailable or outside your assigned workspace.",
  409: "This record already exists or has changed. Review the current data before trying again.",
  422: "Check the highlighted information and try again.",
  429: "Too many requests. Try again shortly.",
};

export class ApiError extends Error {
  constructor(readonly status: number, readonly fields: string[] = []) {
    super(defaultMessages[status] ?? (status ? "Velora could not complete this request." : "Velora could not reach the API. Check the connection and try again."));
  }
}

function fieldNames(data: unknown): string[] {
  if (!data || typeof data !== "object" || !("detail" in data) || !Array.isArray(data.detail)) return [];
  return data.detail.flatMap((detail: unknown) => {
    if (!detail || typeof detail !== "object" || !("loc" in detail) || !Array.isArray(detail.loc)) return [];
    const field: unknown = detail.loc.at(-1);
    return typeof field === "string" ? [field] : [];
  });
}

async function request<T>(operation: Promise<{data?: T; error?: unknown; response: Response}>): Promise<T> {
  try {
    const { data, error, response } = await operation;
    if (!response.ok || data === undefined) throw new ApiError(response.status, fieldNames(error));
    return data;
  } catch (error) {
    if (error instanceof ApiError || (error instanceof DOMException && error.name === "AbortError")) throw error;
    throw new ApiError(0);
  }
}

export function createApi(token: string, expire?: () => void) {
  const api = createClient<paths>({
    baseUrl: "/api",
    headers: { Authorization: `Bearer ${token}` },
    cache: "no-store",
    redirect: "error",
    credentials: "omit",
    referrerPolicy: "no-referrer",
  });
  api.use({ onResponse({ response }) { if (response.status === 401) expire?.(); } });

  return {
    session: (signal?: AbortSignal) => request(api.GET("/workspace/session", { signal })),
    counts: (signal?: AbortSignal) => request(api.GET("/workspace/counts", { signal })),
    clients: (q: string, hasCases: boolean | undefined, offset: number, signal?: AbortSignal) => {
      const params = { query: { has_cases: hasCases, offset } };
      return q ? request(api.POST("/workspace/clients/search", { body: { name_or_reference: q }, params, signal }))
        : request(api.GET("/workspace/clients", { params, signal }));
    },
    client: (id: string, signal?: AbortSignal) =>
      request(api.GET("/workspace/clients/{client_id}", { params: { path: { client_id: id } }, signal })),
    createClient: (body: ClientCreate) => request(api.POST("/workspace/clients", { body })),
    createCase: (body: CaseCreate) => request(api.POST("/cases", { body })),
    cases: (clientId: string | undefined, offset: number, limit: number, signal?: AbortSignal) =>
      request(api.GET("/workspace/cases", { params: { query: { client_id: clientId, offset, limit } }, signal })),
    case: (id: string, signal?: AbortSignal) =>
      request(api.GET("/workspace/cases/{case_id}", { params: { path: { case_id: id } }, signal })),
    profile: (id: string, body: ProfileUpdate) =>
      request(api.PATCH("/workspace/cases/{case_id}/profile", { params: { path: { case_id: id } }, body })),
    activity: (kind: "AUDIT" | "NOTIFICATIONS", offset: number, scope: { caseId?: string; clientId?: string },
      signals: { signal?: AbortSignal; limit: number }) => request(api.GET("/workspace/activity", {
      params: { query: { kind, offset, case_id: scope.caseId, client_id: scope.clientId, limit: signals.limit } },
      signal: signals.signal,
    })),
    acknowledge: async (caseId: string, id: string) => {
      await request(api.POST("/cases/{case_id}/notifications/{notification_id}/acknowledge", {
        params: { path: { case_id: caseId, notification_id: id } },
      }));
    },
    documents: (id: string, offset: number, signal?: AbortSignal) =>
      request(api.GET("/cases/{case_id}/documents", { params: { path: { case_id: id }, query: { offset } }, signal })),
    drafts: (id: string, offset: number, signal?: AbortSignal) =>
      request(api.GET("/cases/{case_id}/return/drafts", { params: { path: { case_id: id }, query: { offset } }, signal })),
    ask: (id: string, question: string, space: "CASE" | "OFFICIAL", signal?: AbortSignal) =>
      request(api.POST("/cases/{case_id}/assistant/query", {
        params: { path: { case_id: id } }, body: { question, space }, signal,
      })),
    report: (id: string, draftId: string, archive: boolean, signal?: AbortSignal) =>
      request(api.GET("/cases/{case_id}/return/drafts/{draft_id}/report", {
        params: { path: { case_id: id, draft_id: draftId }, query: { archive } },
        parseAs: "blob", signal,
      })),
  };
}

export type WorkspaceApi = ReturnType<typeof createApi>;
