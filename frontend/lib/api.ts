// API client for the frontend.
// The browser uses same-origin routes. Next.js forwards versioned requests to FastAPI.

const BASE_URL = "/api";

export class ApiError extends Error {
  status: number;

  constructor(message: string, status: number, readonly detail?: unknown) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

export async function apiRequest(
  path: string,
  options: RequestInit = {},
) {
  const url = `${BASE_URL}${path}`;
  const response = await fetch(url, {
    ...options,
    headers: {
      "Content-Type": "application/json",
      ...options.headers,
    },
  });

  if (!response.ok) {
    const error = await response.json().catch(() => ({}));
    throw new ApiError(
      typeof error?.detail === "string" ? error.detail : `API error: ${response.status}`,
      response.status,
      error?.detail,
    );
  }

  return response.json();
}

export const transactions = {
  list: (params?: Record<string, string>) => {
    const search = params ? `?${new URLSearchParams(params)}` : "";
    return apiRequest(`/v1/transactions${search}`);
  },
};

export const orders = {
  list: (params?: Record<string, string>) => {
    const search = params ? `?${new URLSearchParams(params)}` : "";
    return apiRequest(`/v1/orders${search}`);
  },
};

export const positions = {
  list: () => apiRequest(`/v1/positions`),
};

export const transactionPlans = {
  create: (body: unknown) =>
    apiRequest(`/v1/transaction-plans`, {
      method: "POST",
      body: JSON.stringify(body),
    }),
};

export const workspacePlans = {
  invite: (workspaceId: string, body: unknown) =>
    apiRequest(`/v1/workspaces/${encodeURIComponent(workspaceId)}/invitations`, {
      method: "POST",
      body: JSON.stringify(body),
    }),
  accept: (workspaceId: string, token: string) =>
    apiRequest(
      `/v1/workspaces/${encodeURIComponent(workspaceId)}/invitations/${encodeURIComponent(
        token
      )}/accept`,
      { method: "POST" }
    ),
  list: (workspaceId: string, params?: Record<string, string>) => {
    const search = params ? `?${new URLSearchParams(params)}` : "";
    return apiRequest(
      `/v1/workspaces/${encodeURIComponent(workspaceId)}/plans${search}`
    );
  },
  create: (workspaceId: string, body: unknown, headers?: Record<string, string>) =>
    apiRequest(`/v1/workspaces/${encodeURIComponent(workspaceId)}/plans`, {
      headers,
      method: "POST",
      body: JSON.stringify(body),
    }),
  get: (workspaceId: string, planId: string) =>
    apiRequest(
      `/v1/workspaces/${encodeURIComponent(workspaceId)}/plans/${encodeURIComponent(
        planId
      )}`, { cache: "no-store" }
    ),
  decide: (workspaceId: string, planId: string, body: unknown, headers?: Record<string, string>) =>
    apiRequest(
      `/v1/workspaces/${encodeURIComponent(workspaceId)}/plans/${encodeURIComponent(
        planId
      )}/decisions`,
      {
        method: "POST",
        body: JSON.stringify(body),
        headers,
      }
    ),
  evidence: {
    create: (workspaceId: string, body: unknown) =>
      apiRequest(`/v1/workspaces/${encodeURIComponent(workspaceId)}/evidence`, {
        method: "POST",
        body: JSON.stringify(body),
      }),
  },
};

export const aiResearch = {
  memo: (body: unknown) =>
    apiRequest(`/v1/ai/research`, {
      method: "POST",
      body: JSON.stringify(body),
    }),
  signal: (body: unknown) =>
    apiRequest(`/v1/ai/signal`, {
      method: "POST",
      body: JSON.stringify(body),
    }),
  summarize: (body: unknown) =>
    apiRequest(`/v1/ai/summarize`, {
      method: "POST",
      body: JSON.stringify(body),
    }),
  chat: (body: unknown) =>
    apiRequest(`/v1/ai/chat`, {
      method: "POST",
      body: JSON.stringify(body),
    }),
};
