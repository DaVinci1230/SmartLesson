import { API_BASE_URL, apiFetch } from "@/lib/api-client";
import type { Branding, BrandingAdmin } from "@/types/branding";

/** Public: the login page needs it before anyone signs in. */
export const getBranding = () => apiFetch<Branding>("/api/branding", { skipAuth: true });

export const logoSrc = (logoUrl: string | null) => (logoUrl ? `${API_BASE_URL}${logoUrl}` : null);

// ---- admin
export const getBrandingAdmin = () => apiFetch<BrandingAdmin>("/api/admin/settings/branding");
export const updateBrandingNames = (body: { institution_name: string; college_name: string }) =>
  apiFetch<BrandingAdmin>("/api/admin/settings/branding", { method: "PUT", body });
export function uploadLogo(file: File) {
  const form = new FormData();
  form.append("file", file);
  return apiFetch<BrandingAdmin>("/api/admin/settings/branding/logo", { method: "POST", body: form });
}
export const removeLogo = () => apiFetch<BrandingAdmin>("/api/admin/settings/branding/logo", { method: "DELETE" });
