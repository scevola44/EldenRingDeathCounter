import { findModuleChild } from "@decky/ui";
import { FC, useEffect, useState } from "react";

// Method A: draw inside Steam's own UI and ask Steam to keep it visible over the
// game, the way it does for notifications. The function that does this is not
// public, so it is found by its contents and may disappear with a Steam update.
// Technique from rossimo/decky-pip (BSD-3-Clause, see THIRD_PARTY.md).
const NOTIFICATION = 1;
type UseUIComposition = (composition: number, name?: string) => unknown;

const useUIComposition: UseUIComposition | undefined = findModuleChild((module: any) => {
  if (typeof module !== "object") return undefined;
  for (const key in module) {
    if (typeof module[key] !== "function") continue;
    const source = module[key].toString();
    if (
      source.includes("AddMinimumCompositionStateRequest") &&
      source.includes("ChangeMinimumCompositionStateRequest") &&
      source.includes("RemoveMinimumCompositionStateRequest") &&
      !source.includes("m_mapCompositionStateRequests")
    ) {
      return module[key];
    }
  }
  return undefined;
});

export const steamOverlaySupported = useUIComposition !== undefined;

let lines: string[] = [];
const listeners = new Set<(lines: string[]) => void>();

export function setSteamOverlay(next: string[]) {
  lines = next;
  listeners.forEach((listener) => listener(next));
}

const KeepSteamVisible: FC = () => {
  useUIComposition!(NOTIFICATION, "ErdcOverlay");
  return null;
};

export const SteamOverlay: FC = () => {
  const [shown, setShown] = useState(lines);
  useEffect(() => {
    listeners.add(setShown);
    setShown(lines);
    return () => {
      listeners.delete(setShown);
    };
  }, []);

  if (!shown.length || !steamOverlaySupported) return null;
  return (
    <>
      <KeepSteamVisible />
      <div
        style={{
          position: "fixed", top: 14, right: 14, zIndex: 7002, pointerEvents: "none",
          padding: "6px 12px", background: "rgba(0, 0, 0, 0.55)", color: "#f2e6c9",
          textAlign: "right", fontWeight: "bold",
        }}
      >
        {shown.map((line, index) => (
          <div key={index} style={{ fontSize: index ? 17 : 24 }}>{line}</div>
        ))}
      </div>
    </>
  );
};
