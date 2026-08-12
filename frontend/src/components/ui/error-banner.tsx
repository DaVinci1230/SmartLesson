import { AlertTriangle } from "lucide-react";
import { Button } from "@/components/ui/button";

/** Retry-able error state for backend connectivity failures (502/503/504, network). */
export function ErrorBanner({
  message,
  onRetry,
  retrying,
}: {
  message: string;
  onRetry?: () => void;
  retrying?: boolean;
}) {
  return (
    <div className="flex items-start gap-3 rounded-lg border border-danger/30 bg-danger/10 p-3.5 text-sm">
      <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-danger" aria-hidden="true" />
      <div className="flex-1 space-y-2">
        <p className="text-foreground/90">{message}</p>
        {onRetry && (
          <Button
            type="button"
            variant="secondary"
            className="h-8 px-3 text-xs"
            onClick={onRetry}
            loading={retrying}
          >
            Retry
          </Button>
        )}
      </div>
    </div>
  );
}
