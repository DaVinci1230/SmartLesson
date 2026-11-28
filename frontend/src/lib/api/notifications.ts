import { apiFetch } from "@/lib/api-client";
import type { NotificationList } from "@/types/notification";

export const listNotifications = (limit = 20) => apiFetch<NotificationList>(`/api/notifications?limit=${limit}`);
export const getUnreadCount = () => apiFetch<{ unread: number }>("/api/notifications/unread-count");
export const markNotificationRead = (id: number) =>
  apiFetch<{ unread: number }>(`/api/notifications/${id}/read`, { method: "POST" });
export const markAllNotificationsRead = () =>
  apiFetch<{ unread: number }>("/api/notifications/read-all", { method: "POST" });
