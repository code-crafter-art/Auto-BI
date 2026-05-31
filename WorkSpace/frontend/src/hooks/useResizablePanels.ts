"use client";

import { useCallback, useEffect, useRef, useState } from "react";

const STORAGE_KEY = "omni-panel-sizes";
const MIN_PANEL_PX = 180;
const SIDEBAR_MIN_PX = 200;
const INSPECTOR_MIN_PX = 220;

export interface PanelSizes {
  left: number;   // percentage
  center: number; // percentage
  right: number;  // percentage
}

function loadSavedSizes(): PanelSizes | null {
  if (typeof window === "undefined") return null;
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    if (!raw) return null;
    const parsed = JSON.parse(raw);
    if (
      typeof parsed?.left === "number" &&
      typeof parsed?.center === "number" &&
      typeof parsed?.right === "number"
    ) {
      return parsed;
    }
  } catch {
    /* ignore */
  }
  return null;
}

function saveSizes(sizes: PanelSizes) {
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(sizes));
  } catch {
    /* ignore */
  }
}

export function useResizablePanels(
  containerRef: React.RefObject<HTMLDivElement | null>,
  defaultSizes: PanelSizes = { left: 18, center: 60, right: 22 }
) {
  const [sizes, setSizes] = useState<PanelSizes>(defaultSizes);
  const [dragging, setDragging] = useState<"left-center" | "center-right" | null>(null);
  const dragStartX = useRef(0);
  const dragStartSizes = useRef<PanelSizes>(sizes);
  const [hydrated, setHydrated] = useState(false);

  // Defer localStorage read to after hydration to prevent SSR mismatch
  useEffect(() => {
    const saved = loadSavedSizes();
    if (saved) setSizes(saved);
    setHydrated(true);
  }, []);

  const onMouseDown = useCallback(
    (which: "left-center" | "center-right", e: React.MouseEvent) => {
      e.preventDefault();
      setDragging(which);
      dragStartX.current = e.clientX;
      dragStartSizes.current = { ...sizes };
    },
    [sizes]
  );

  useEffect(() => {
    if (!dragging) return;

    const onMouseMove = (e: MouseEvent) => {
      const container = containerRef.current;
      if (!container) return;

      const rect = container.getBoundingClientRect();
      const totalW = rect.width;
      if (totalW <= 0) return;

      const dx = e.clientX - dragStartX.current;
      const dpct = (dx / totalW) * 100;

      const start = dragStartSizes.current;
      let newLeft = start.left;
      let newCenter = start.center;
      let newRight = start.right;

      if (dragging === "left-center") {
        newLeft = start.left + dpct;
        newCenter = start.center - dpct;

        // Enforce min widths
        const leftPx = (newLeft / 100) * totalW;
        const centerPx = (newCenter / 100) * totalW;
        if (leftPx < SIDEBAR_MIN_PX) {
          newLeft = (SIDEBAR_MIN_PX / totalW) * 100;
          newCenter = start.left + start.center - newLeft;
        }
        if (centerPx < MIN_PANEL_PX) {
          newCenter = (MIN_PANEL_PX / totalW) * 100;
          newLeft = start.left + start.center - newCenter;
        }
        newRight = start.right; // unchanged
      } else {
        // center-right
        newCenter = start.center + dpct;
        newRight = start.right - dpct;

        const centerPx = (newCenter / 100) * totalW;
        const rightPx = (newRight / 100) * totalW;
        if (centerPx < MIN_PANEL_PX) {
          newCenter = (MIN_PANEL_PX / totalW) * 100;
          newRight = start.center + start.right - newCenter;
        }
        if (rightPx < INSPECTOR_MIN_PX) {
          newRight = (INSPECTOR_MIN_PX / totalW) * 100;
          newCenter = start.center + start.right - newRight;
        }
        newLeft = start.left; // unchanged
      }

      // Clamp
      newLeft = Math.max(10, Math.min(45, newLeft));
      newCenter = Math.max(25, Math.min(75, newCenter));
      newRight = Math.max(12, Math.min(40, newRight));

      setSizes({ left: newLeft, center: newCenter, right: newRight });
    };

    const onMouseUp = () => {
      setDragging((prev) => {
        // Save sizes after drag ends
        if (prev) {
          // read latest sizes from closure — we need to use a ref
          // We'll use a small timeout to get the latest state
          setTimeout(() => {
            setSizes((current) => {
              saveSizes(current);
              return current;
            });
          }, 0);
        }
        return null;
      });
    };

    document.addEventListener("mousemove", onMouseMove);
    document.addEventListener("mouseup", onMouseUp);
    document.body.style.cursor = "col-resize";
    document.body.style.userSelect = "none";

    return () => {
      document.removeEventListener("mousemove", onMouseMove);
      document.removeEventListener("mouseup", onMouseUp);
      document.body.style.cursor = "";
      document.body.style.userSelect = "";
    };
  }, [dragging, containerRef]);

  // Persist on every sizes change (debounced)
  useEffect(() => {
    saveSizes(sizes);
  }, [sizes]);

  return { sizes, dragging, onMouseDown };
}
