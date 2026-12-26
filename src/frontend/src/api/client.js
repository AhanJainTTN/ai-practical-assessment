import { formatApiError } from "../utils/errors.js";

const API_BASE_URL = import.meta.env.VITE_API_URL ?? "http://localhost:8000";

async function request(path, options = {}) {
  const response = await fetch(`${API_BASE_URL}${path}`, {
    ...options,
    headers: {
      "Content-Type": "application/json",
      ...options.headers,
    },
  });

  if (!response.ok) {
    const errorBody = await response.json().catch(() => ({}));
    throw new Error(
      formatApiError(errorBody.detail, `Request failed with status ${response.status}`),
    );
  }

  if (response.status === 204) {
    return null;
  }

  const contentType = response.headers.get("content-type") ?? "";
  if (contentType.includes("application/json")) {
    return response.json();
  }

  return response.text();
}

async function requestBlob(path) {
  const response = await fetch(`${API_BASE_URL}${path}`);

  if (!response.ok) {
    const errorBody = await response.json().catch(() => ({}));
    throw new Error(
      formatApiError(errorBody.detail, `Request failed with status ${response.status}`),
    );
  }

  return response.blob();
}

function actingUserQuery(actingUserId) {
  return `actingUserId=${encodeURIComponent(String(actingUserId))}`;
}

export const apiClient = {
  getUsers: () => request("/api/users"),
  getTickets: (actingUserId, status) => {
    const params = new URLSearchParams({ actingUserId: String(actingUserId) });
    if (status) {
      params.set("status", status);
    }
    return request(`/api/tickets?${params}`);
  },
  getTicket: (actingUserId, id) =>
    request(`/api/tickets/${id}?${actingUserQuery(actingUserId)}`),
  createTicket: (actingUserId, payload) =>
    request(`/api/tickets?${actingUserQuery(actingUserId)}`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  updateTicket: (actingUserId, id, payload) =>
    request(`/api/tickets/${id}?${actingUserQuery(actingUserId)}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),
  transitionTicket: (actingUserId, id, status) =>
    request(`/api/tickets/${id}/transitions?${actingUserQuery(actingUserId)}`, {
      method: "POST",
      body: JSON.stringify({ status }),
    }),
  createComment: (actingUserId, ticketId, payload) =>
    request(`/api/tickets/${ticketId}/comments?${actingUserQuery(actingUserId)}`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  exportTicketsCsv: (actingUserId) =>
    requestBlob(`/api/tickets/export.csv?${actingUserQuery(actingUserId)}`),
  postAssistantChat: (payload) =>
    request("/api/assistant/chat", { method: "POST", body: JSON.stringify(payload) }),
  getAssistantConversations: (actingUserId) =>
    request(`/api/assistant/conversations?actingUserId=${encodeURIComponent(String(actingUserId))}`),
  getAssistantConversation: (actingUserId, conversationId) =>
    request(
      `/api/assistant/conversations/${conversationId}?actingUserId=${encodeURIComponent(String(actingUserId))}`,
    ),
};

export function downloadBlob(blob, filename) {
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  link.click();
  URL.revokeObjectURL(url);
}
