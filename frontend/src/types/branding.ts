// Mirrors api/settings_schemas.py — keep in sync with the backend.
export interface Branding {
  institution_name: string;
  college_name: string;
  /** Relative API path to the logo image, or null when none is configured. */
  logo_url: string | null;
}

export interface BrandingAdmin extends Branding {
  logo: { content_type: string; size: number; sha256: string } | null;
  updated_at: string | null;
  updated_by: string | null;
}
