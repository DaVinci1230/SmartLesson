"use client";

import { ChangeEvent, FormEvent, useEffect, useRef, useState } from "react";
import { ImagePlus, Trash2 } from "lucide-react";
import { LoginBrandPanel } from "@/components/brand/login-brand-panel";
import { Button } from "@/components/ui/button";
import { Card, CardDescription, CardTitle } from "@/components/ui/card";
import { ErrorBanner } from "@/components/ui/error-banner";
import { Input } from "@/components/ui/input";
import { getBrandingAdmin, removeLogo, updateBrandingNames, uploadLogo } from "@/lib/api/branding";
import { ApiError } from "@/lib/api-client";
import { PRODUCT_NAME, useBranding } from "@/lib/branding";
import { formatDateTime } from "@/lib/format";
import type { BrandingAdmin } from "@/types/branding";

const MAX_KB = 500;
const ACCEPT = "image/png,image/jpeg,image/svg+xml,.png,.jpg,.jpeg,.svg";

/** Settings → Branding: names + logo, with a live preview of the login page. All changes are audited. */
export default function BrandingSettingsPage() {
  const { refresh: refreshAppBranding } = useBranding();
  const [data, setData] = useState<BrandingAdmin | null>(null);
  const [institution, setInstitution] = useState("");
  const [college, setCollege] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [saved, setSaved] = useState<string | null>(null);
  const [busy, setBusy] = useState<"names" | "upload" | "remove" | null>(null);
  const fileRef = useRef<HTMLInputElement>(null);

  function apply(d: BrandingAdmin) {
    setData(d);
    setInstitution(d.institution_name);
    setCollege(d.college_name);
    refreshAppBranding();
  }

  useEffect(() => {
    getBrandingAdmin()
      .then(apply)
      .catch((err) => setError(err instanceof ApiError ? err.message : "Couldn't load branding settings."));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  async function run(kind: "names" | "upload" | "remove", fn: () => Promise<BrandingAdmin>, message: string) {
    setError(null);
    setSaved(null);
    setBusy(kind);
    try {
      apply(await fn());
      setSaved(message);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "That change couldn't be saved.");
    } finally {
      setBusy(null);
    }
  }

  function saveNames(e: FormEvent) {
    e.preventDefault();
    if (!institution.trim() || !college.trim()) return setError("Both names are required.");
    void run("names", () => updateBrandingNames({ institution_name: institution.trim(), college_name: college.trim() }), "Names saved.");
  }

  function onFile(e: ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    e.target.value = "";
    if (!file) return;
    if (file.size > MAX_KB * 1024) return setError(`Logo must be at most ${MAX_KB} KB (this file is ${Math.ceil(file.size / 1024)} KB).`);
    void run("upload", () => uploadLogo(file), "Logo uploaded.");
  }

  const dirty = data !== null && (institution.trim() !== data.institution_name || college.trim() !== data.college_name);
  const preview = { institution_name: institution || "—", college_name: college || "—", logo_url: data?.logo_url ?? null };

  return (
    <div className="animate-fade-in-up space-y-6">
      <div className="space-y-1">
        <p className="text-xs font-semibold uppercase tracking-[0.18em] text-primary-strong">Settings</p>
        <h1 className="font-display text-3xl font-bold text-foreground">Branding</h1>
        <p className="text-sm text-muted-foreground">
          Shown on the sign-in page, the app header and sidebar, and at the top of exported TOS and question papers.
          {data?.updated_at && ` Last changed ${formatDateTime(data.updated_at)}${data.updated_by ? ` by ${data.updated_by}` : ""}.`}
        </p>
      </div>

      {error && <ErrorBanner message={error} />}
      {saved && (
        <p role="status" className="rounded-lg border border-success/30 bg-success/10 p-3 text-sm text-success">
          {saved}
        </p>
      )}

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <div className="space-y-6">
          <Card className="space-y-4">
            <div className="space-y-1">
              <CardTitle>Names</CardTitle>
              <CardDescription>The preview updates as you type; nothing changes for others until you save.</CardDescription>
            </div>
            <form onSubmit={saveNames} className="space-y-4" noValidate>
              <div className="space-y-1.5">
                <label htmlFor="inst" className="text-sm font-medium text-foreground">
                  Institution name
                </label>
                <Input id="inst" maxLength={200} value={institution} onChange={(e) => setInstitution(e.target.value)} />
              </div>
              <div className="space-y-1.5">
                <label htmlFor="college" className="text-sm font-medium text-foreground">
                  College name
                </label>
                <Input id="college" maxLength={200} value={college} onChange={(e) => setCollege(e.target.value)} />
              </div>
              <div className="flex justify-end">
                <Button type="submit" loading={busy === "names"} disabled={!dirty}>
                  Save names
                </Button>
              </div>
            </form>
          </Card>

          <Card className="space-y-4">
            <div className="space-y-1">
              <CardTitle>Logo</CardTitle>
              <CardDescription>
                PNG, JPG or SVG, up to {MAX_KB} KB. Stored in the database, so backups include it. SVGs containing
                scripts or external links are rejected.
              </CardDescription>
            </div>
            <div className="flex flex-wrap items-center gap-3">
              <input ref={fileRef} type="file" accept={ACCEPT} onChange={onFile} className="hidden" aria-label="Choose a logo file" />
              <Button variant="secondary" loading={busy === "upload"} onClick={() => fileRef.current?.click()}>
                <ImagePlus className="h-4 w-4" aria-hidden="true" />
                {data?.logo ? "Replace logo" : "Upload logo"}
              </Button>
              {data?.logo && (
                <Button variant="ghost" className="text-danger hover:text-danger" loading={busy === "remove"} onClick={() => void run("remove", removeLogo, "Logo removed.")}>
                  <Trash2 className="h-4 w-4" aria-hidden="true" />
                  Remove
                </Button>
              )}
              <p className="text-xs text-muted-foreground">
                {data?.logo
                  ? `${data.logo.content_type.replace("image/", "").toUpperCase()} · ${Math.ceil(data.logo.size / 1024)} KB`
                  : "No logo — a gold graduation-cap mark is shown instead."}
              </p>
            </div>
          </Card>
        </div>

        <div className="space-y-2">
          <p className="text-xs font-semibold uppercase tracking-[0.18em] text-muted-foreground">Sign-in page preview</p>
          <div className="overflow-hidden rounded-xl border border-border shadow-card" aria-label="Login page preview">
            <div className="grid grid-cols-2">
              <LoginBrandPanel branding={preview} className="min-h-[420px] scale-100 px-6 py-8 [&_h1]:text-2xl [&_p]:text-xs" />
              <div className="flex flex-col justify-between bg-background p-6">
                <div className="space-y-2">
                  <p className="text-[10px] font-semibold uppercase tracking-[0.2em] text-primary-strong">Faculty &amp; Staff Access</p>
                  <p className="font-display text-xl font-bold text-foreground">Sign In</p>
                  <div className="space-y-2 pt-3" aria-hidden="true">
                    <div className="h-8 rounded-md border border-border bg-elevated" />
                    <div className="h-8 rounded-md border border-border bg-elevated" />
                    <div className="h-8 rounded-md bg-primary" />
                  </div>
                </div>
                <p className="text-[10px] text-muted-foreground">
                  © {new Date().getFullYear()} {preview.institution_name} · {PRODUCT_NAME}
                </p>
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
