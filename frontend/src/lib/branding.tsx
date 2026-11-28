"use client";

import { createContext, useCallback, useContext, useEffect, useState } from "react";
import { getBranding } from "@/lib/api/branding";
import type { Branding } from "@/types/branding";

/** Shown until /api/branding answers (and if it can't be reached). */
export const DEFAULT_BRANDING: Branding = {
  institution_name: "Holy Child Central Colleges, Inc.",
  college_name: "College of Computer Studies",
  logo_url: null,
};

export const PRODUCT_NAME = "SmartLesson AI";

interface BrandingValue {
  branding: Branding;
  refresh: () => void;
}

const Ctx = createContext<BrandingValue>({ branding: DEFAULT_BRANDING, refresh: () => undefined });

/** App-wide branding (institution/college names, logo) from the public endpoint. */
export function BrandingProvider({ children }: { children: React.ReactNode }) {
  const [branding, setBranding] = useState<Branding>(DEFAULT_BRANDING);
  const refresh = useCallback(() => {
    getBranding()
      .then(setBranding)
      .catch(() => undefined); // keep defaults; never block the app on branding
  }, []);
  useEffect(refresh, [refresh]);
  return <Ctx.Provider value={{ branding, refresh }}>{children}</Ctx.Provider>;
}

export const useBranding = () => useContext(Ctx);
